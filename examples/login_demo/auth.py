"""Synthetic accounts for the disposable HTTP contract demo only."""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()


class Login(BaseModel):
    name: str
    code: str


@app.get("/health")
def health():
    return {"ready": True}


@app.post("/login")
def login(form: Login):
    accounts = {"ada": 17, "sam": 23}
    if form.name not in accounts or form.code != "demo":
        raise HTTPException(status_code=401, detail="invalid")
    profile = {"user_id": accounts[form.name]}
    return {"id": profile["id"], "name": form.name}
