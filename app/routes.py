"""Flask routes for the Syncthing Conflict Resolver."""

import os

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from .differ import compute_diff
from .kdbx_differ import compare_databases
from .kdbx_resolver import merge_databases
from .resolver import keep_conflict, keep_original, resolve_hunks
from .scanner import (
    count_siblings,
    find_conflict_by_id,
    find_next_sibling,
    group_conflicts,
    scan_folder,
)

bp = Blueprint("main", __name__)


def _resolve_url_for(conflict):
    """Return the appropriate resolve URL for a conflict."""
    if conflict.is_kdbx:
        return url_for("main.resolve_kdbx", conflict_id=conflict.id)
    return url_for("main.resolve", conflict_id=conflict.id)


def _redirect_after_resolve(folder, resolved_conflict):
    """Redirect to next sibling conflict, or index if none remain."""
    nxt = find_next_sibling(folder, resolved_conflict)
    if nxt is not None:
        return redirect(_resolve_url_for(nxt))
    return redirect(url_for("main.index"))


@bp.route("/")
def index():
    """List all conflicts found in the configured folder."""
    folder = current_app.config["SCR_FOLDER"]
    conflicts = scan_folder(folder)
    groups = group_conflicts(conflicts)
    is_htmx = request.headers.get("HX-Request") == "true"
    if is_htmx:
        return render_template(
            "partials/conflict_list.html",
            groups=groups,
        )
    return render_template("index.html", groups=groups)


@bp.route("/resolve/<conflict_id>")
def resolve(conflict_id):
    """Show side-by-side diff for a specific conflict."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found. It may have already been resolved.", "warning")
        return redirect(url_for("main.index"))

    if not conflict.original_exists:
        flash(
            "Original file no longer exists. You can only keep or discard the conflict.",
            "warning",
        )

    if not conflict.is_text:
        # For binary files, only offer keep-original / keep-conflict
        all_conflicts = scan_folder(folder)
        sibling_count = count_siblings(all_conflicts, conflict)
        siblings = [
            c for c in all_conflicts
            if c.relative_original == conflict.relative_original
        ]
        sibling_index = next(
            (i + 1 for i, c in enumerate(siblings) if c.id == conflict.id), 1
        )
        return render_template(
            "resolve_binary.html",
            conflict=conflict,
            sibling_count=sibling_count,
            sibling_index=sibling_index,
        )

    # Read file contents
    try:
        with open(conflict.original_path, "r", errors="replace") as f:
            original_content = f.read()
        with open(conflict.conflict_path, "r", errors="replace") as f:
            conflict_content = f.read()
    except OSError as e:
        flash(f"Error reading files: {e}", "error")
        return redirect(url_for("main.index"))

    hunks = compute_diff(original_content, conflict_content)

    all_conflicts = scan_folder(folder)
    sibling_count = count_siblings(all_conflicts, conflict)
    # Determine this conflict's position among its siblings (newest=1)
    siblings = [
        c for c in all_conflicts
        if c.relative_original == conflict.relative_original
    ]
    sibling_index = next(
        (i + 1 for i, c in enumerate(siblings) if c.id == conflict.id), 1
    )

    return render_template(
        "resolve.html",
        conflict=conflict,
        hunks=hunks,
        original_content=original_content,
        conflict_content=conflict_content,
        sibling_count=sibling_count,
        sibling_index=sibling_index,
    )


@bp.route("/resolve/<conflict_id>/keep-original", methods=["POST"])
def do_keep_original(conflict_id):
    """Quick action: keep original file, delete conflict."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found.", "warning")
        return redirect(url_for("main.index"))

    try:
        keep_original(conflict.original_path, conflict.conflict_path, folder)
        flash(f"Kept original: {conflict.display_name}", "success")
    except (ValueError, OSError) as e:
        flash(f"Error: {e}", "error")
        return redirect(url_for("main.index"))

    return _redirect_after_resolve(folder, conflict)


@bp.route("/resolve/<conflict_id>/keep-conflict", methods=["POST"])
def do_keep_conflict(conflict_id):
    """Quick action: replace original with conflict, delete conflict file."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found.", "warning")
        return redirect(url_for("main.index"))

    try:
        keep_conflict(conflict.original_path, conflict.conflict_path, folder)
        flash(f"Kept conflict version: {conflict.display_name}", "success")
    except (ValueError, OSError) as e:
        flash(f"Error: {e}", "error")
        return redirect(url_for("main.index"))

    return _redirect_after_resolve(folder, conflict)


@bp.route("/resolve/<conflict_id>/merge", methods=["POST"])
def do_merge(conflict_id):
    """Apply per-hunk merge choices."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found.", "warning")
        return redirect(url_for("main.index"))

    # Read file contents to recompute hunks
    try:
        with open(conflict.original_path, "r", errors="replace") as f:
            original_content = f.read()
        with open(conflict.conflict_path, "r", errors="replace") as f:
            conflict_content = f.read()
    except OSError as e:
        flash(f"Error reading files: {e}", "error")
        return redirect(url_for("main.index"))

    hunks = compute_diff(original_content, conflict_content)

    # Parse choices from form data: hunk_0=original, hunk_1=conflict, etc.
    choices = {}
    for hunk in hunks:
        if hunk["type"] == "equal":
            continue
        key = f"hunk_{hunk['index']}"
        choice = request.form.get(key, "original")
        if choice in ("original", "conflict", "both"):
            choices[hunk["index"]] = choice

    try:
        resolve_hunks(
            conflict.original_path,
            conflict.conflict_path,
            folder,
            hunks,
            choices,
        )
        flash(f"Merged: {conflict.display_name}", "success")
    except (ValueError, OSError) as e:
        flash(f"Error: {e}", "error")
        return redirect(url_for("main.index"))

    return _redirect_after_resolve(folder, conflict)


# === KeePass KDBX routes ===


@bp.route("/resolve-kdbx/<conflict_id>")
def resolve_kdbx(conflict_id):
    """Show password prompt for KDBX conflict resolution."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found.", "warning")
        return redirect(url_for("main.index"))
    if not conflict.is_kdbx:
        flash("Not a KeePass database file.", "warning")
        return redirect(url_for("main.index"))

    return render_template("resolve_kdbx_unlock.html", conflict=conflict)


@bp.route("/resolve-kdbx/<conflict_id>/unlock", methods=["POST"])
def resolve_kdbx_unlock(conflict_id):
    """Decrypt both KDBX databases and show entry-level diff."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found.", "warning")
        return redirect(url_for("main.index"))

    password = request.form.get("password", "")
    if not password:
        flash("Password is required.", "error")
        return redirect(url_for("main.resolve_kdbx", conflict_id=conflict_id))

    try:
        diff = compare_databases(
            conflict.original_path, conflict.conflict_path, password
        )
    except Exception as e:
        flash(f"Failed to unlock databases: {e}", "error")
        return redirect(url_for("main.resolve_kdbx", conflict_id=conflict_id))

    all_conflicts = scan_folder(folder)
    sibling_count = count_siblings(all_conflicts, conflict)
    siblings = [
        c for c in all_conflicts
        if c.relative_original == conflict.relative_original
    ]
    sibling_index = next(
        (i + 1 for i, c in enumerate(siblings) if c.id == conflict.id), 1
    )

    return render_template(
        "resolve_kdbx.html",
        conflict=conflict,
        diff=diff,
        sibling_count=sibling_count,
        sibling_index=sibling_index,
    )


_MUTATING_ACTIONS = frozenset({"conflict", "add", "delete"})


@bp.route("/resolve-kdbx/<conflict_id>/merge", methods=["POST"])
def resolve_kdbx_merge(conflict_id):
    """Apply KDBX merge choices."""
    folder = current_app.config["SCR_FOLDER"]
    conflict = find_conflict_by_id(folder, conflict_id)
    if conflict is None:
        flash("Conflict not found.", "warning")
        return redirect(url_for("main.index"))

    # Parse choices: entry_<uuid>=original|conflict|add|delete|keep|skip
    choices = {}
    for key, value in request.form.items():
        if key.startswith("entry_"):
            uuid_str = key[len("entry_"):]
            if value in ("original", "conflict", "add", "delete", "keep", "skip"):
                choices[uuid_str] = value

    needs_merge = any(v in _MUTATING_ACTIONS for v in choices.values())

    if needs_merge:
        password = request.form.get("password", "")
        if not password:
            flash("Password is required to apply merge.", "error")
            return redirect(url_for("main.resolve_kdbx", conflict_id=conflict_id))

        try:
            merge_databases(
                conflict.original_path,
                conflict.conflict_path,
                password,
                choices,
            )
            flash(f"Merged KeePass database: {conflict.display_name}", "success")
        except Exception as e:
            flash(f"Merge failed: {e}", "error")
            return redirect(url_for("main.index"))
    else:
        # No mutations — just delete the conflict file, no password needed
        try:
            os.remove(conflict.conflict_path)
            flash(f"Kept original: {conflict.display_name}", "success")
        except OSError as e:
            flash(f"Error: {e}", "error")
            return redirect(url_for("main.index"))

    return _redirect_after_resolve(folder, conflict)
