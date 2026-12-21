from datetime import datetime
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Name = Annotated[str, Field(min_length=1, max_length=120)]
Ids = list[Annotated[str, Field(min_length=1, max_length=36)]]
Permissions = dict[str, list[str]]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Limits(Input):
    restrictions: Permissions | None


class Contact(Input):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize(cls, v):
        if len(v) > 254:
            raise ValueError("Email too long")
        return v.lower()


class Settings(Contact):
    name: Name
    address: str = Field(max_length=500)
    description: str = Field(max_length=2000)
    logo: str = Field(max_length=500)
    date_format: Literal["ISO", "UK", "US"]


class GroupInput(Input):
    name: Name
    permissions: Permissions


class Group(BaseModel):
    id: str
    name: str
    permissions: Permissions
    members: Ids


class Invite(Contact):
    groups: Ids


class Invitation(BaseModel):
    id: str
    email: str
    groups: Ids
    status: Literal["pending","accepted","cancelled","expired"]
    created_at: datetime
    expires_at: datetime


class Profile(Contact):
    name: Name
    status: Literal["active","inactive"]


class Employee(BaseModel):
    id: str
    name: str
    email: str
    status: str
    groups: Ids
    restrictions: Permissions | None
    effective: Permissions
    created_at: datetime


class Acceptance(Input):
    name: Name


class Transition(Input):
    status: Literal["cancelled"]


class Dashboard(BaseModel):
    company: Settings
    employees: int
    active: int
    groups: int
    pending: int
