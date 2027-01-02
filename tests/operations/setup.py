OPERATIONS: list = []
KNOWN: list = []
NOT_PLAYED: dict[str, str] = dict.fromkeys((
    "access.py write_lock",
    "access_cli.py _create_folders",
    "access_cli.py export",
    "access_cli.py purge",
    "access_plan.py _replace",
    "bootstrap.py Run.write",
    "bootstrap.py _make_link",
    "bootstrap.py _remove_link",
    "bootstrap.py link_skills",
    "bootstrap.py refresh_scope_claude_md",
    "bootstrap.py replace_text",
    "bootstrap.py run_scope",
    "contextsettings.py _drop_superseded",
    "contextsettings.py _save_record",
    "contextsettings.py _tidy",
    "contextsettings.py _write",
    "denyrules.py _Settings.write",
    "denyrules.py _write_record",
), "ticket 08 plays it")
