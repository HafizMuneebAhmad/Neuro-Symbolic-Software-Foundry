from copy import deepcopy
from typing import Any

from foundry.graph.state import (
    FoundryState,
    merge_records
)

from foundry.graph.state_validator import (
    FoundryStateValidator
)


class StateTransactionError(RuntimeError):
    pass

class StateTransaction:

    DICTIONARY_FIELDS = frozenset({
        "tasks",
        "agent_results",
        "verification_reports",
        "sandbox_reports"
    })

    LIST_FIELDS = frozenset({
        "errors"
    })

    @classmethod
    def apply(
        cls,
        state: FoundryState,
        updates: dict[str, Any]
    ) -> FoundryState:

        candidate = deepcopy(state)

        try:

            for field, value in updates.items():

                if field not in FoundryState.__annotations__:
                    raise ValueError(
                        f"Unknown state field: {field}"
                    )

                if field in cls.DICTIONARY_FIELDS:

                    candidate[field] = merge_records(
                        candidate.get(field, {}),
                        deepcopy(value)
                    )

                elif field in cls.LIST_FIELDS:

                    candidate[field] = (
                        candidate.get(field, [])
                        + deepcopy(value)
                    )

                else:

                    candidate[field] = deepcopy(value)

            FoundryStateValidator.validate(candidate)

        except (ValueError, TypeError, KeyError, AttributeError) as exc:

            raise StateTransactionError(
                f"State transaction rejected: {exc}"
            ) from exc

        return candidate
    
    @classmethod
    def apply_batch(
        cls,
        state: FoundryState,
        updates: list[dict[str, Any]]
    ) -> FoundryState:

        merged_updates = {}

        for update in updates:

            for field, value in update.items():

                if field in cls.DICTIONARY_FIELDS:

                    existing = merged_updates.get(field, {})

                    for key, record in value.items():

                        if key in existing and existing[key] != record:
                            raise StateTransactionError(
                                f"Conflicting update: {field}.{key}"
                            )

                    merged_updates[field] = merge_records(
                        existing,
                        value
                    )

                elif field in cls.LIST_FIELDS:

                    merged_updates[field] = (
                        merged_updates.get(field, []) + value
                    )

                else:

                    if (
                        field in merged_updates
                        and merged_updates[field] != value
                    ):
                        raise StateTransactionError(
                            f"Conflicting state field: {field}"
                        )

                    merged_updates[field] = value

        return cls.apply(state, merged_updates)