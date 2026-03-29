"""Apply merge choices to KeePass (.kdbx) databases.

Opens both databases, applies per-entry choices, saves the result
to the original path, and deletes the conflict file.
"""

import os
from uuid import UUID

from pykeepass import PyKeePass


def merge_databases(
    original_path: str,
    conflict_path: str,
    password: str | None = None,
    choices: dict[str, str] | None = None,
    keyfile: str | None = None,
    transformed_key: bytes | None = None,
) -> None:
    """Apply merge choices and save the result.

    choices: dict of UUID string -> action:
      - "original": keep the original entry (no change)
      - "conflict": replace entry with conflict version
      - "add": add entry from conflict that doesn't exist in original
      - "delete": remove entry from original
      - "keep": keep entry in original (for entries removed in conflict)
      - "skip": don't add entry from conflict

    Writes the merged result to original_path, deletes conflict_path.
    """
    choices = choices or {}
    kw = {"keyfile": keyfile}
    if transformed_key is not None:
        kw["transformed_key"] = transformed_key
    else:
        kw["password"] = password
    kp_orig = PyKeePass(original_path, **kw)
    kp_conf = PyKeePass(conflict_path, **kw)

    conf_entries = {str(e.uuid): e for e in kp_conf.entries or []}

    for uuid_str, action in choices.items():
        if action == "original" or action == "keep":
            # No change needed
            continue

        elif action == "conflict":
            # Update original entry with conflict entry's fields
            orig_entry = _find_entry_by_uuid(kp_orig, uuid_str)
            conf_entry = conf_entries.get(uuid_str)
            if orig_entry and conf_entry:
                orig_entry.title = conf_entry.title or ""
                orig_entry.username = conf_entry.username or ""
                orig_entry.password = conf_entry.password or ""
                orig_entry.url = conf_entry.url or ""
                orig_entry.notes = conf_entry.notes or ""
                if conf_entry.tags:
                    orig_entry.tags = conf_entry.tags

        elif action == "add":
            # Add a new entry from conflict to original
            conf_entry = conf_entries.get(uuid_str)
            if conf_entry:
                kp_orig.add_entry(
                    kp_orig.root_group,
                    title=conf_entry.title or "",
                    username=conf_entry.username or "",
                    password=conf_entry.password or "",
                    url=conf_entry.url or "",
                    notes=conf_entry.notes or "",
                )

        elif action == "delete":
            # Remove entry from original
            orig_entry = _find_entry_by_uuid(kp_orig, uuid_str)
            if orig_entry:
                kp_orig.delete_entry(orig_entry)

        elif action == "skip":
            continue

    kp_orig.save(transformed_key=transformed_key)
    os.remove(conflict_path)


def _find_entry_by_uuid(kp: PyKeePass, uuid_str: str):
    """Find an entry in a database by UUID string."""
    target = UUID(uuid_str)
    for entry in kp.entries or []:
        if entry.uuid == target:
            return entry
    return None
