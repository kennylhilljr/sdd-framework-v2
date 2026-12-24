"""Risk categories of a change. They come from file paths and from nothing else."""

import re

# The names match the categories Foreman uses, so its rules apply without a translation table.
RULES = [
    (
        "workflow_change",
        r"^\.github/(workflows|actions)/|^\.gitlab-ci|^\.circleci/|(^|/)Jenkinsfile$",
    ),
    (
        "agent_instructions",
        r"(^|/)(AGENTS|CLAUDE|GEMINI|SKILL)\.md$|(^|/)\.(claude|codex|cursor)/|(^|/)\.mcp\.json$",
    ),
    (
        "secrets_auth",
        r"(^|/)\.env|\.(pem|key|p12)$|(^|[/_.-])(auth|oauth|login|session|secret|credential|permission|password)s?([/_.-]|$)|CODEOWNERS$",
    ),
    ("migration", r"(^|/)migrations?/"),
    ("production_deploy", r"(^|[/_.-])deploy([/_.-]|$)|\.(tf|tfvars)$"),
    (
        "install_scripts",
        r"(^|/)(install|bootstrap|setup)[^/]*\.sh$|(^|/)(hooks|\.husky|launchd|systemd)/|\.plist$|^\.gitmodules$",
    ),
    ("public_release", r"(^|/)LICENSE"),
    (
        "dependency",
        r"(^|/)(package(-lock)?\.json|pnpm-lock\.yaml|yarn\.lock|requirements[^/]*\.txt|pyproject\.toml|uv\.lock"
        r"|poetry\.lock|Cargo\.(toml|lock)|go\.(mod|sum)|Gemfile(\.lock)?)$",
    ),
]
RULES = [(name, re.compile(rx, re.I)) for name, rx in RULES]
HIGH = {
    "workflow_change",
    "agent_instructions",
    "secrets_auth",
    "migration",
    "production_deploy",
    "install_scripts",
    "public_release",
}
FULL = {"migration", "production_deploy"}


def categories(paths):
    return sorted({name for p in paths for name, rx in RULES if rx.search(p)})


def risk(paths, planned="normal"):
    """High when a path or the plan says so. A plan can raise the risk and never lower it."""
    # sdd: SDD-36
    return "high" if planned == "high" or HIGH & set(categories(paths)) else "normal"


def count(n, noun):
    return f"{n} {noun}{'' if n == 1 else 's'}"


def size(requirements, jobs, paths, planned="normal"):
    """The size a piece of work needs, and why."""
    found = set(categories(paths))
    # sdd: SDD-3
    if found & FULL:
        return "full", f"the files touch {', '.join(sorted(found & FULL))}"
    if requirements > 40 or jobs > 12:
        return "full", f"{count(requirements, 'requirement')} and {count(jobs, 'job')}"
    if risk(paths, planned) == "high":
        return (
            "standard",
            f"high risk: {', '.join(sorted(found & HIGH)) or 'the plan says so'}",
        )
    if requirements > 8 or jobs > 3:
        return (
            "standard",
            f"{count(requirements, 'requirement')} and {count(jobs, 'job')}",
        )
    return (
        "small",
        f"{count(requirements, 'requirement')}, {count(jobs, 'job')} and no high risk files",
    )
