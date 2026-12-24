"""Run the built frontend and API together on a disposable local database."""
import asyncio
import os
from pathlib import Path
import secrets
import socket
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pymongo import MongoClient
import uvicorn

from app.api import college_admin
from app import main
from app.rag import ingestion, retriever as rag
from app.api import super_admin
from app.core.tenant_schema import install


FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


async def run():
    name = 'campusgpt_test_' + uuid4().hex
    url = 'mongodb://127.0.0.1:27017/' + name
    password = secrets.token_urlsafe(20)
    os.environ.update(MONGO_URI=url, JWT_SECRET_KEY=secrets.token_hex(32),
                      GROQ_API_KEY='offline', HF_HUB_OFFLINE='1', ANONYMIZED_TELEMETRY='False')
    super_admin.scrape_logo = AsyncMock(return_value='/mark.svg')
    rag.ChatGroq = MagicMock()
    rag.ChatGroq.return_value.bind.return_value.invoke.return_value.content = (
        '{"claims":[{"answer":"Course registration closes on March 12.",'
        '"evidence":[1]}]}'
    )
    (FRONTEND / '.qa').mkdir(exist_ok=True)
    with rag.fitz.open() as pdf:
        pdf.new_page()
        page = pdf.new_page(width=480, height=610)
        page.insert_text((30, 55), 'WESTBRIDGE UNIVERSITY', fontsize=11)
        page.insert_text((30, 106), 'Course registration', fontsize=24)
        page.insert_text((30, 147), 'Course registration closes on March 12.', fontsize=14)
        pdf.save(FRONTEND / '.qa' / 'Handbook.pdf')
    root = FastAPI()
    root.mount('/api', main.app)
    root.mount('/', StaticFiles(directory=FRONTEND / 'dist', html=True))
    with TemporaryDirectory() as tmp, MongoClient(url, serverSelectionTimeoutMS=4000) as client, socket.socket() as sock:
        college_admin.UPLOAD_ROOT = Path(tmp) / 'uploads'
        ingestion.DB_PATH = Path(tmp) / 'chroma'
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        try:
            await super_admin.create_super_admin('owner@university.edu', password)
            async with main.lifespan(main.app):
                await install(main.app.state.db)
                server = uvicorn.Server(uvicorn.Config(root, log_level='warning'))
                task = asyncio.create_task(server.serve(sockets=[sock]))
                try:
                    while not server.started:
                        if task.done():
                            raise RuntimeError('Test server failed to start')
                        await asyncio.sleep(.05)
                    browser = await asyncio.create_subprocess_exec(
                        'node', 'tests/browser.mjs', cwd=FRONTEND,
                        env={**os.environ, 'QA_PASSWORD': password, 'QA_URL': f'http://127.0.0.1:{port}/'},
                    )
                    if await browser.wait():
                        raise RuntimeError('Browser test failed')
                finally:
                    server.should_exit = True
                    await task
        finally:
            if ingestion._client.cache_info().currsize:
                ingestion._store.cache_clear()
                ingestion._client().close()
            client.drop_database(name)


if __name__ == '__main__':
    asyncio.run(run())