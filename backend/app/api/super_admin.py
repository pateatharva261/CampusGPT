"""Protected college management and an operator-only super admin CLI."""

import argparse
import asyncio
import base64
import socket
from datetime import datetime, timezone
from getpass import getpass
from ipaddress import ip_address
from urllib.parse import urljoin

import aiohttp
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import HttpUrl, TypeAdapter, ValidationError
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..core.academic_catalog import seed_catalogs
from ..core.database import connect, get_db
from ..core.models import AdminDecision, AdminOut, CollegeCreate, CollegeOut, Email, Password, RequestBody, RequestDecision
from ..core.security import hash_password, require_super_admin

router = APIRouter(
    prefix="/super-admin", tags=["Super admin"], dependencies=[Depends(require_super_admin)]
)
MAX_HTML = 2_000_000


def _public_socket(address):
    # Check the actual destination of every connection, including redirects.
    family, kind, protocol, _, sockaddr = address
    ip = ip_address(sockaddr[0])
    if not ip.is_global or ip.is_multicast or sockaddr[1] not in (80, 443):
        raise OSError("Blocked non-public destination.")
    return socket.socket(family, kind, protocol)


def _web_url(url: str) -> str | None:
    try:
        parsed = HttpUrl(url)
    except ValidationError:
        return None
    if parsed.username or parsed.password or parsed.port not in (80, 443):
        return None
    if parsed.host:
        try:
            ip = ip_address(parsed.host.strip("[]"))
        except ValueError:
            pass
        else:
            if not ip.is_global or ip.is_multicast:
                return None
    return str(parsed)


def extract_logo(html: bytes, page_url: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    base = soup.find("base", href=True)
    if base:
        page_url = urljoin(page_url, base["href"])
    selectors = (
        'img[itemprop="logo"], img[alt*="logo" i], img[src*="logo" i], img[class*="logo" i]',
        '[class*="logo" i] img, [id*="logo" i] img, header img, .navbar-brand img',
        'link[rel~="apple-touch-icon"], link[rel~="icon"]',
    )
    for selector in selectors:
        for tag in soup.select(selector):
            for attr in ("data-src", "src", "href"):
                if tag.get(attr):
                    candidate = _web_url(urljoin(page_url, tag[attr].strip()))
                    if candidate:
                        return candidate
    return None


async def _favicon(url: str) -> str | None:
    """Store a bounded copy of the public site's icon, without forwarding URL paths or tokens."""
    host = HttpUrl(url).host
    if not host or "." not in host:
        return None
    try:
        async with asyncio.timeout(5), aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(socket_factory=_public_socket), trust_env=False,
        ) as session:
            async with session.get("https://www.google.com/s2/favicons",
                                   params={"domain": host, "sz": "128"}, max_redirects=3) as response:
                if response.status != 200 or response.content_type != "image/png":
                    return None
                data = bytearray()
                async for chunk in response.content.iter_chunked(16384):
                    data.extend(chunk)
                    if len(data) > 196608:
                        return None
                if data.startswith(b"\x89PNG\r\n\x1a\n"):
                    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")
    except (aiohttp.ClientError, OSError, ValueError):
        return None
    return None


async def scrape_logo(url: str) -> str | None:
    if not _web_url(url):
        return None
    icon = await _favicon(url)
    if icon:
        return icon
    try:
        connector = aiohttp.TCPConnector(socket_factory=_public_socket)
        async with asyncio.timeout(8), aiohttp.ClientSession(
            connector=connector, trust_env=False, cookie_jar=aiohttp.DummyCookieJar(),
            headers={"Accept": "text/html", "Accept-Encoding": "identity"}, auto_decompress=False,
        ) as session:
            for _ in range(4):
                url = _web_url(url)
                if not url:
                    return None
                async with session.get(url, allow_redirects=False) as response:
                    if response.status in (301, 302, 303, 307, 308) and response.headers.get("Location"):
                        url = urljoin(str(response.url), response.headers["Location"])
                        continue
                    if response.status != 200 or response.content_type not in ("text/html", "application/xhtml+xml"):
                        return None
                    html = bytearray()
                    async for block in response.content.iter_chunked(65536):
                        html.extend(block)
                        if len(html) > MAX_HTML:
                            return None
                    return await asyncio.to_thread(extract_logo, bytes(html), str(response.url))
    except (aiohttp.ClientError, OSError, ValueError, UnicodeError):
        return None
    return None


class LogoRequest(RequestBody):
    website_url: HttpUrl


@router.post("/logo")
async def preview_logo(data: LogoRequest):
    return {"logo_url": await scrape_logo(str(data.website_url))}


@router.get("/colleges")
async def list_colleges(
    offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db=Depends(get_db),
):
    rows = await db.colleges.find({}, {"_id": 0, "name": 1, "college_id": 1, "logo_url": 1,
                                       "short_name": 1, "cet_code": 1, "location": 1, "is_verified": 1,
                                       "allowed_email_domains": 1, "official_website": 1,
                                       "official_domain": 1, "website_url": 1}).sort(
        "college_id", 1).skip(offset).limit(limit).to_list(length=limit)
    admins = db.college_admins.find(
        {"college_id": {"$in": [c["college_id"] for c in rows]}},
        {"_id": 0, "college_id": 1, "admin_id": 1, "name": 1, "email": 1, "status": 1, "verification_status": 1, "is_sample": 1},
    )
    by_college = {admin["college_id"]: admin async for admin in admins}
    return [{**c, "admin": by_college.get(c["college_id"])} for c in rows]


@router.post("/colleges", response_model=CollegeOut, status_code=201)
async def create_college(data: CollegeCreate, db=Depends(get_db)):
    college = data.registry_record()
    if not _web_url(college["website_url"]):
        raise HTTPException(422, "Enter a public college website URL.")
    college["logo_url"] = await scrape_logo(college["website_url"])
    try:
        # Motor adds _id to its input. Keep that internal field out of the response.
        await db.colleges.insert_one(college.copy())
    except DuplicateKeyError:
        raise HTTPException(409, "College code or an email domain is already registered.") from None
    await seed_catalogs(db, [college["college_id"]])
    return college


@router.get("/requests", response_model=list[AdminOut])
@router.get("/pending-admins", response_model=list[AdminOut], include_in_schema=False)
async def pending_admins(
    offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=100),
    db=Depends(get_db),
):
    cursor = db.admin_requests.find({"verification_status": "PENDING"})
    return await cursor.sort([("created_at", 1), ("admin_id", 1)]).skip(offset).limit(limit).to_list(length=limit)


@router.patch("/requests/{request_id}", response_model=AdminOut)
async def review_request(request_id: str, data: RequestDecision,
                         reviewer=Depends(require_super_admin), db=Depends(get_db)):
    approved = data.action == "APPROVE"
    if approved and data.rejection_reason:
        raise HTTPException(422, "A reason can only be provided for rejection.")
    changes = {
        "status": "approved" if approved else "rejected",
        "verification_status": "VERIFIED" if approved else "REJECTED",
        "is_verified": approved, "reviewed_by": str(reviewer["_id"]),
        "reviewed_at": datetime.now(timezone.utc), "rejection_reason": data.rejection_reason or None,
    }
    # The unique college_id slot is the binding. A stale decision cannot approve a replacement.
    admin = await db.college_admins.find_one_and_update(
        {"admin_id": request_id, "request_id": request_id, "role": "college_admin",
         "verification_status": "PENDING", "status": "pending", "is_verified": False},
        {"$set": changes}, return_document=ReturnDocument.AFTER,
    )
    if admin:
        return admin
    if await db.college_admins.find_one({"admin_id": request_id}, {"_id": 1}):
        raise HTTPException(409, "Application already reviewed.")
    raise HTTPException(404, "Application not found.")


@router.patch("/verify-admin/{admin_id}", response_model=AdminOut, include_in_schema=False)
async def verify_admin(admin_id: str, data: AdminDecision, reviewer=Depends(require_super_admin), db=Depends(get_db)):
    decision = RequestDecision(action="APPROVE" if data.is_verified else "REJECT")
    return await review_request(admin_id, decision, reviewer, db)


async def create_super_admin(email: str, password: str) -> None:
    email = TypeAdapter(Email).validate_python(email)
    secret = TypeAdapter(Password).validate_python(password)
    async with connect() as db:
        await db.super_admins.insert_one({
            "email": email, "password_hash": await hash_password(secret),
            "created_at": datetime.now(timezone.utc),
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a super admin using local database access.")
    parser.add_argument("email")
    args = parser.parse_args()
    password = getpass("New super admin password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords differ.")
    try:
        asyncio.run(create_super_admin(args.email, password))
    except ValidationError:
        parser.error("Provide a valid email and a password of 8 to 256 characters.")
    except DuplicateKeyError:
        parser.error("Super admin already exists.")
    print("Super admin created.")
