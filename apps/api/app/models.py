from pydantic import BaseModel, ConfigDict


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
    diet: str
    maxPrice: int
    spice: str
    avoid: list[str]
    mustHave: list[str]
    mood: str


class Member(DomainModel):
    id: str
    name: str
    upiHandle: str
    diet: str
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
