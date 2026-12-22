from fastapi import APIRouter

from .. import auth
from ..schemas import Login

router = APIRouter()


@router.post("/login")
def login(body: Login):
    return auth.login(body.email, body.password)
