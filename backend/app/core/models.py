"""API request and response schemas. Database hashes never enter responses."""

from datetime import datetime
from typing import Annotated, Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import (AfterValidator, AliasChoices, BaseModel, ConfigDict, EmailStr, Field, HttpUrl,
                      SecretStr, StringConstraints, field_validator)

Role = Literal["super_admin", "college_admin", "student"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
CODE_PATTERN = r"^([0-9]{5}|[CUS]-[0-9]{3,6})$"
CollegeID = Annotated[str, StringConstraints(strip_whitespace=True, pattern=CODE_PATTERN)]
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Password = Annotated[SecretStr, Field(min_length=8, max_length=256)]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CollegeCreate(RequestBody):
    name: Name
    college_id: CollegeID
    short_name: Name | None = None
    location: Name | None = None
    official_website: HttpUrl = Field(validation_alias=AliasChoices("official_website", "website_url"))
    allowed_email_domains: list[str] = Field(
        min_length=1, max_length=30,
        validation_alias=AliasChoices("allowed_email_domains", "official_domain"),
    )

    @field_validator("allowed_email_domains", mode="before")
    @classmethod
    def normalize_domains(cls, value):
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, list) or not all(isinstance(d, str) for d in value):
            raise ValueError("Provide institutional email domains.")
        domains = []
        for item in value:
            try:
                domain = validate_email("user@" + item.strip().removeprefix("@").lower(),
                                        check_deliverability=False).domain
            except EmailNotValidError as exc:
                raise ValueError("Use an exact domain such as mitaoe.ac.in.") from exc
            if domain in {"gmail.com", "outlook.com", "yahoo.com", "hotmail.com", "icloud.com", "rediffmail.com"}:
                raise ValueError("Use an institutional email domain.")
            if domain not in domains:
                domains.append(domain)
        return domains

    @field_validator("official_website")
    @classmethod
    def validate_website(cls, value: HttpUrl) -> HttpUrl:
        if value.username or value.password or value.port not in (80, 443):
            raise ValueError("Use a public HTTP(S) URL without credentials on port 80 or 443.")
        return value

    def registry_record(self) -> dict:
        record = self.model_dump(mode="json", exclude_none=True, include=set(CollegeCreate.model_fields))
        if self.official_website.path == "/" and not self.official_website.query and not self.official_website.fragment:
            record["official_website"] = record["official_website"].removesuffix("/")
        # Retain the primary domain and website fields for existing clients.
        record.update(official_domain=self.allowed_email_domains[0],
                      website_url=str(self.official_website), is_verified=True)
        return record


class CollegeOut(CollegeCreate):
    official_domain: str
    website_url: HttpUrl
    is_verified: bool
    logo_url: str | None


class Registration(RequestBody):
    name: Name
    email: Email
    password: Password


class StudentRegister(Registration):
    department: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class AdminRegister(Registration):
    name: Name = Field(validation_alias=AliasChoices("name", "full_name"))
    college_id: CollegeID
    designation: Name
    employee_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


Verification = Literal["PENDING", "VERIFIED", "REJECTED"]


class CatalogCreate(RequestBody):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class CatalogItem(BaseModel):
    id: str
    college_id: CollegeID
    name: str
    active: bool


class CatalogStatus(RequestBody):
    active: bool = Field(strict=True)


class DepartmentAssignment(RequestBody):
    department: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class StudentRegistered(BaseModel):
    student_id: str
    name: str
    email: str


class StudentOut(StudentRegistered):
    college_id: str
    department: str


class AdminOut(BaseModel):
    admin_id: str
    request_id: str
    role: Literal["college_admin"]
    verification_status: Verification
    designation: str
    employee_id: str
    college_name: str
    created_at: datetime
    reviewed_at: datetime | None = None
    rejection_reason: str | None = None
    is_sample: bool = False
    name: str
    email: str
    college_id: str
    status: Literal["pending", "approved", "rejected"]
    is_verified: bool


class AdminDecision(RequestBody):
    is_verified: bool = Field(strict=True)


class RequestDecision(RequestBody):
    action: Literal["APPROVE", "REJECT"]
    rejection_reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None

    @field_validator("action", mode="before")
    @classmethod
    def normalize_action(cls, value):
        return value.upper() if isinstance(value, str) else value


class Login(RequestBody):
    email: Email
    password: Password
    role: Role


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


DocumentVisibility = Literal["active", "archived"]


class DocumentStatusChange(RequestBody):
    status: DocumentVisibility


class DocumentOut(BaseModel):
    doc_id: str
    college_id: str
    filename: str
    department: str
    academic_year: str
    stage: Literal["extracting", "chunking", "embedding", "indexed", "failed"]
    status: DocumentVisibility
    chunk_count: int
    error: str | None = None
    created_at: datetime
    updated_at: datetime


class UnansweredQueryOut(BaseModel):
    query_id: str
    question: str
    department: str | None = None
    created_at: datetime


class StudentQuery(RequestBody):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    session_id: str | None = None


class Citation(BaseModel):
    filename: str
    page_number: int
    snippet: str
    doc_id: str


class ChatTurn(BaseModel):
    question: str
    answer: str
    sources: list[Citation]
    sources_found: int | None = None
    created_at: datetime


class SessionOut(BaseModel):
    session_id: str
    messages: list[ChatTurn]
    updated_at: datetime
