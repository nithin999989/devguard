"""Validated, project-relative DevGuard settings."""

import os
from pathlib import Path
from typing import Any, Literal, TypeVar

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator

Severity = Literal["error", "warn", "info"]
Format = Literal["console", "json", "sarif", "junit"]


class DevGuardError(Exception):
    """Actionable configuration or runtime failure."""


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)


class Company(Model):
    name: str


class Project(Company):
    team: str
    contact: str | None = None


class Package(Model):
    external: str
    internal: str = Field(pattern=r"^[\w@./-]+$")
    docs: str | None = None
    severity: Severity = "error"
    languages: list[str] = []
    use_cases: list[str] = []
    version: str | None = None
    example: str | None = None


class Security(Model):
    no_hardcoded_secrets: Severity | None = None
    no_pii_in_logs: Severity | None = None
    no_sql_concatenation: Severity | None = None
    no_vulnerable_packages: Severity | None = None
    vulnerable_packages: list[str] = []


class Logging(Model):
    enforce_structured: bool = False
    forbidden: list[str] = []
    required_fields: list[str] = []


class Testing(Model):
    minimum_coverage: float = Field(default=0, ge=0, le=100)
    require_tests_for_bugfixes: bool = False


class Debt(Model):
    require_ticket_in_todos: bool = False
    max_todo_age_days: int | None = Field(default=None, gt=0)


class Docs(Model):
    require_runbook: bool = False
    require_codeowners: bool = False


class Rules(Model):
    packages: list[Package] = []
    security: Security = Security()
    logging: Logging = Logging()
    testing: Testing = Testing()
    tech_debt: Debt = Debt()
    docs: Docs = Docs()

    @model_validator(mode="after")
    def unique(self) -> "Rules":
        """Prevent ambiguous or cyclic rewrites."""
        names = [p.external for p in self.packages]
        if len(names) != len(set(names)) or any(p.internal in names for p in self.packages):
            raise ValueError("Duplicate or chained package rule")
        return self


class Source(Model):
    type: Literal["local", "confluence", "notion", "url"]
    path: Path | None = None
    url: str | None = None
    urls: list[str] = []
    token: SecretStr | None = None
    spaces: list[str] = []
    database_ids: list[str] = []

    @model_validator(mode="after")
    def required(self) -> "Source":
        """Require fields for the selected source."""
        if not {
            "local": self.path,
            "url": self.urls,
            "notion": self.token and self.database_ids,
            "confluence": self.token and self.url and self.spaces,
        }[self.type]:
            raise ValueError(f"Incomplete {self.type} knowledge source")
        return self


class Knowledge(Model):
    sources: list[Source] = []
    stale_days: int = Field(default=90, gt=0)
    top_k: int = Field(default=3, gt=0)


class VectorDB(Model):
    provider: Literal["chroma", "pinecone", "pgvector", "weaviate"] = "chroma"
    connection: str | None = None


class LLM(Model):
    provider: Literal["anthropic", "openai", "azure", "ollama"] = "anthropic"
    model: str = "claude-3-5-sonnet-20241022"
    api_key: SecretStr | None = None
    max_tokens: int = Field(default=512, gt=0)


class Slack(Model):
    webhook: SecretStr
    channel: str | None = None


class Jira(Model):
    url: str
    token: SecretStr
    project_key: str
    auto_create_tickets: bool = False


class Github(Model):
    token: SecretStr
    post_pr_comments: bool = False
    block_merge_on_error: bool = True


class Integrations(Model):
    slack: Slack | None = None
    jira: Jira | None = None
    github: Github | None = None


class CI(Model):
    block_on_error: bool = True
    auto_fix: bool = False
    report_format: Format = "console"


class Config(Model):
    company: Company
    project: Project
    rules: Rules = Rules()
    knowledge_base: Knowledge = Knowledge()
    vector_db: VectorDB = VectorDB()
    llm: LLM = LLM()
    integrations: Integrations = Integrations()
    ci_cd: CI = CI()
    exclude: list[str] = []


T = TypeVar("T", bound=Model)


def load(path: Path, model: type[T]) -> T:
    """Validate YAML without interpolating secrets into parser errors."""
    try:
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8-sig")))
    except ValidationError as exc:
        raise DevGuardError(
            f"{path}: {exc.errors(include_input=False, include_url=False, include_context=False)}"
        ) from None
    except (OSError, UnicodeError, yaml.YAMLError):
        raise DevGuardError(f"Cannot read {path}. Check the file and YAML syntax.") from None


def resolve(value: SecretStr | str | None) -> str:
    """Expand environment references only at the point of use."""
    raw = value.get_secret_value() if isinstance(value, SecretStr) else value
    expanded = os.path.expandvars(raw or "")
    if not expanded or "${" in expanded:
        raise DevGuardError("Set the required environment variable for this integration.")
    return expanded


class Document(Model):
    type: Literal["HLD", "LLD", "RUNBOOK"]
    path: Path
    version: str = "unversioned"


class Managed(Project):
    name: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
    repo: str
    docs: list[Document] = []


class Role(Company):
    can: list[str]


class Team(Model):
    team: str
    projects: list[str]
    role: str


class Access(Model):
    roles: list[Role]
    teams: list[Team]


class Admin(Model):
    company: Company
    projects: list[Managed]
    global_rules: Rules = Rules()
    project_rules: dict[str, Rules] = {}
    access_control: Access

    def allowed(self, project: str, write: bool = False) -> bool:
        """Use the trusted launcher's team mapping and assigned projects."""
        team = os.environ.get("DEVGUARD_TEAM", "developers")
        required = (
            {"upload_docs", "upload_docs_own_project"}
            if write
            else {"view_all", "view_own_project", "read_context"}
        )
        for grant in self.access_control.teams:
            if grant.team == team and ("*" in grant.projects or project in grant.projects):
                return any(
                    r.name == grant.role and required.intersection(r.can)
                    for r in self.access_control.roles
                )
        return False


def configured(path: Path) -> Config:
    """Merge organization, service and project policies in specificity order."""
    cfg = load(path, Config)
    admin_path = path.parent.parent / "devguard-admin.yaml"
    if not admin_path.exists():
        return cfg
    admin = load(admin_path, Admin)
    if (
        admin.company != cfg.company
        or cfg.project.name != path.parent.name
        or not any(p.name == cfg.project.name for p in admin.projects)
    ):
        raise DevGuardError("Project does not match the organization registry")
    layers = [admin.global_rules, cfg.rules, admin.project_rules.get(cfg.project.name, Rules())]
    merged: dict[str, Any] = {}
    packages = {}
    for layer in layers:
        for pkg in layer.packages:
            packages[pkg.external] = pkg
        for name, value in layer.model_dump(exclude_unset=True, exclude={"packages"}).items():
            merged.setdefault(name, {}).update(value)
    cfg.rules = Rules.model_validate({**merged, "packages": list(packages.values())})
    return cfg


def discover(path: Path, config: Path | None = None) -> Path:
    """Find the nearest project or respect an explicit policy."""
    if config:
        return config.resolve()
    path = path.resolve()
    for base in (path, *path.parents):
        if (base / "devguard.yaml").is_file():
            return base / "devguard.yaml"
    raise DevGuardError(f"No devguard.yaml above {path}. Run devguard init.")
