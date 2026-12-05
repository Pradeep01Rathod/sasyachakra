from typing import Any


def get_remaining_residue_kg(field: Any) -> int:
    """Return explicit remaining residue kg, preserving 0 as genuinely zero."""
    if isinstance(field, dict):
        rem = field.get("remaining_residue_kg")
        if rem is not None:
            return max(0, int(rem))
        return max(0, int(field["residue_kg"]))

    rem = getattr(field, "remaining_residue_kg", None)
    if rem is not None:
        return max(0, int(rem))
    return max(0, int(field.residue_kg))
