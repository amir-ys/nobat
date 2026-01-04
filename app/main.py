from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, Path, Depends
from fastapi.params import Query
from pydantic import BaseModel, AfterValidator, Field, HttpUrl, validate_email

from database import create_db_and_tables
from enum import Enum


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(lifespan=lifespan, debug=True)


@app.get("/ping")
async def root():
    return {"message": "pong"}


class PathC(str, Enum):
    Ali = "Ali"
    Amiri = "Amiri"


@app.get('/test/{path}')
async def test(path: PathC,
               a: Annotated[list[str] | None, Query(min_length=3, max_length=20, alias="pg", deprecated=True)] = ["for",
                                                                                                                  "bar"]):
    return {
        "path": path,
        "a": a,
    }


def is_exist(a: str):
    if a == 'a':
        return True
    if a == 'b':
        return True
    return False


@app.get('/test/2/{path}')
async def test(path: PathC, a: Annotated[str | None, AfterValidator(is_exist)]):
    return {
        "path": path,
        "a": a,
    }


class Image(BaseModel):
    id: int
    title: str

class Item(BaseModel):
    id : int
    url : HttpUrl
    title: str
    des: str | None = None
    image: list[Image]

async def common_parameters(q: str | None = None, skip: int = 0, limit: int = 100):
    return {"q": q, "skip": skip, "limit": limit}

@app.post('/item' , dependencies=[Depends(common_parameters)])
async def item(i : common_parameters):
    return {
        "path": i
    }


