from pydantic import BaseModel, ConfigDict


class SchemaBase(BaseModel):
    """Base de todos os schemas: lê atributos de objetos e remove espaços nas pontas dos textos."""

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
