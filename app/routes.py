"""Flask routes for the Syncthing Conflict Resolver."""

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
from .resolver import keep_conflict, keep_original, resolve_hunks
from .scanner import count_siblings, find_conflict_by_id, scan_folder

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    """List all conflicts found in the configured folder."""
    folder = current_app.config["SCR_FOLDER"]
    conflicts = scan_folder(folder)
    sibling_counts = {c.id: count_siblings(conflicts, c) for c in conflicts}
    is_htmx = request.headers.get("HX-Request") == "true"
    if is_htmx:
        return render_template(
            "partials/conflict_list.html",
            conflicts=conflicts,
            sibling_counts=sibling_counts,
        )
    return render_template(
        "index.html", conflicts=conflicts, sibling_counts=sibling_counts
    )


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
        return render_template(
            "resolve_binary.html",
            conflict=conflict,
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

    return render_template(
        "resolve.html",
        conflict=conflict,
        hunks=hunks,
        original_content=original_content,
        conflict_content=conflict_content,
        sibling_count=sibling_count,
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
