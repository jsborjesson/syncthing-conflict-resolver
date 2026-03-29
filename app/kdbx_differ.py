"""Compare two KeePass (.kdbx) databases entry by entry.

Uses pykeepass to open both databases and match entries by UUID,
producing a structured diff suitable for resolution in the web UI.
"""

from pykeepass import PyKeePass


def _entry_to_dict(entry) -> dict:
    """Extract comparable fields from a pykeepass Entry."""
    group_path = "/".join(
        g.name for g in entry.group.path if g.name
    ) if entry.group else ""
    return {
        "uuid": str(entry.uuid),
        "title": entry.title or "",
        "username": entry.username or "",
        "password": entry.password or "",
        "url": entry.url or "",
        "notes": entry.notes or "",
        "tags": sorted(entry.tags) if entry.tags else [],
        "mtime": entry.mtime,
        "group_path": group_path,
    }


def _diff_fields(original: dict, conflict: dict) -> list[str]:
    """Return list of field names that differ between two entry dicts."""
    compare_fields = ["title", "username", "password", "url", "notes", "tags"]
    return [f for f in compare_fields if original[f] != conflict[f]]


def compare_databases(
    original_path: str,
    conflict_path: str,
    password: str | None = None,
    keyfile: str | None = None,
    transformed_key: bytes | None = None,
) -> dict:
    """Compare two KDBX databases entry by entry.

    Returns a dict with:
      - added: list of entry dicts only in conflict db
      - removed: list of entry dicts only in original db
      - modified: list of dicts with uuid, original, conflict, changed_fields
      - unchanged: count of identical entries
    """
    kw = {"keyfile": keyfile}
    if transformed_key is not None:
        kw["transformed_key"] = transformed_key
    else:
        kw["password"] = password
    kp_orig = PyKeePass(original_path, **kw)
    kp_conf = PyKeePass(conflict_path, **kw)

    orig_entries = {str(e.uuid): e for e in kp_orig.entries or []}
    conf_entries = {str(e.uuid): e for e in kp_conf.entries or []}

    orig_uuids = set(orig_entries.keys())
    conf_uuids = set(conf_entries.keys())

    added = []
    removed = []
    modified = []
    unchanged = 0

    # Entries only in conflict (added)
    for uuid in conf_uuids - orig_uuids:
        added.append(_entry_to_dict(conf_entries[uuid]))

    # Entries only in original (removed in conflict)
    for uuid in orig_uuids - conf_uuids:
        removed.append(_entry_to_dict(orig_entries[uuid]))

    # Entries in both — compare fields
    for uuid in orig_uuids & conf_uuids:
        orig_dict = _entry_to_dict(orig_entries[uuid])
        conf_dict = _entry_to_dict(conf_entries[uuid])
        changed = _diff_fields(orig_dict, conf_dict)
        if changed:
            modified.append({
                "uuid": uuid,
                "original": orig_dict,
                "conflict": conf_dict,
                "changed_fields": changed,
            })
        else:
            unchanged += 1

    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "unchanged": unchanged,
    }
