"""Briques communes : outils, options, tâches en arrière-plan, widgets partagés.

Découpé en base (sans interface), jobs, model (outils et lots, sans interface) et widgets (Qt) ; tout est
réexporté ici : « from ..core import X » fonctionne pour tous les noms."""
from __future__ import annotations

from dataclasses import field  # noqa: F401  (réexporté)

from .base import (  # noqa: F401
    existing_dir,
    existing_file,
    fold,
    from_timestamp,
    utc_from_timestamp,
    _CURRENT,
    APP_NAME,
    APP_VERSION,
    FFMPEG_HINT,
    IS_MAC,
    IS_WINDOWS,
    LIBREOFFICE_HINT,
    STAGE_PREFIX,
    Cancelled,
    ToolError,
    _popen_kwargs,
    app_dir,
    bundle_root,
    child_env,
    csv_safe,
    REGEX_SLOW,
    REGEX_TIMEOUT,
    current_job,
    data_dir,
    dated_output_dir,
    downloads_dir,
    ffmpeg_safe,
    final_dir,
    find_exe,
    fmt_time,
    headless_qt_env,
    headless_qt_fonts,
    human_size,
    make_output_dir,
    open_file,
    out_path,
    output_root,
    parse_time,
    require_exe,
    resources_dir,
    reveal,
    safe_name,
    set_output_root,
    unique_path,
)
from .jobs import (  # noqa: F401
    Job,
)
from .model import (  # noqa: F401
    BatchTool,
    Opt,
    Tool,
    corrupt_input,
    run_batch,
)
from .widgets import (  # noqa: F401
    IMAGE_THUMB_EXT,
    SECRET_FORMATS,
    BatchPage,
    FileList,
    OptionsForm,
    RunPanel,
    StarButton,
    badge,
    clipboard_is_secret,
    copy_text,
    describe_extensions,
    error,
    page_problem,
    header,
    info,
    mono_font,
    notify,
    output_label,
    output_mode,
    panel,
)

__all__ = [n for n in dir() if not n.startswith("_")]
