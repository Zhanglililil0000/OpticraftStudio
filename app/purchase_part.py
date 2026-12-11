"""Purchase details saved with a project independently of the CAD binding."""

from dataclasses import dataclass

@dataclass(frozen=True)
class PurchasePart:
    maker: str = ""
    number: str = ""
    coating: str = ""
    specifications: str = ""

    @property
    def label(self):
        name = " / ".join(value for value in (self.maker, self.number) if value)
        return name or "Unspecified"

    @property
    def parameters(self):
        return "\n".join(value for value in (self.coating, self.specifications) if value)

    def to_data(self):
        return dict(maker=self.maker, number=self.number, specifications=self.parameters)

    @classmethod
    def from_data(cls, record):
        if not isinstance(record, dict) or record.keys() - cls.__dataclass_fields__.keys() or any(
            not isinstance(value, str) for value in record.values()
        ):
            raise ValueError("Invalid purchase details.")
        part = cls(**{key: value.strip() for key, value in record.items()})
        return cls(part.maker, part.number, specifications=part.parameters)
