from pydantic import BaseModel, ConfigDict, Field
from typing import Literal


class DomainModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Gate(DomainModel):
    id: str
    name: str
    lat: float
    lng: float


class Campus(DomainModel):
    id: str
    name: str
    gates: list[Gate]


class Intent(DomainModel):
    cuisines: list[str]
    diet: Literal["veg", "nonveg", "egg", "jain"]
    maxPrice: int = Field(ge=0)
    spice: Literal["mild", "medium", "hot"]
    avoid: list[str]
    mustHave: list[str]
    mood: str


class Member(DomainModel):
    id: str
    name: str
    upiHandle: str
    diet: Literal["veg", "nonveg", "egg", "jain"]
    intentText: str
    parsedIntent: Intent
    status: str


class Squad(DomainModel):
    id: str
    name: str
    campusId: str
    gateId: str
    captainId: str
    budgetPerHead: int
    windowMinutes: int
    members: list[Member]
