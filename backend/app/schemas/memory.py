from pydantic import BaseModel, ConfigDict


class MemoryFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    target: str
    content: str
    characters_used: int
    character_limit: int
    warnings: tuple[str, ...] = ()


class MemoryResponse(BaseModel):
    user: MemoryFileResponse
    workspace: MemoryFileResponse
