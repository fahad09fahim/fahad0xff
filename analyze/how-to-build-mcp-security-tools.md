# How To Build "HexStrike-style" Tools

A practical guide to building an MCP-based cybersecurity automation server
(the kind of thing HexStrike AI is), plus the background and skills you need.

---

## 0. What this tool category actually is

It is a **bridge layer**. It does not invent new security techniques. Its job is:

```
User / LLM agent  -->  MCP server  -->  REST/HTTP layer  -->  shell  -->  real tool (nmap, nuclei, sqlmap...)
                         (tool schema)    (orchestration)      (exec)      (external binary)
```

Core work = **turn an LLM's intent into safe shell commands against security tools, then return structured results.**

You are building 4 things:
1. **A tool catalog** — wrappers around CLI tools.
2. **A transport** — MCP (or REST) so an agent can call them.
3. **An orchestration brain** — decide which tool to run, with what parameters.
4. **A safety layer** — auth, sandboxing, allowlists (the part the original tool skips).

---

## 1. The 3 core building blocks

### Block A — Command execution engine
Runs shell commands, streams output, handles timeouts and errors.

```python
import subprocess, time
from datetime import datetime

def execute_command(command: str, timeout: int = 300) -> dict:
    start = time.time()
    try:
        proc = subprocess.run(
            command, shell=True, capture_output=True,
            text=True, timeout=timeout
        )
        return {
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "return_code": proc.returncode,
            "success": proc.returncode == 0,
            "execution_time": time.time() - start,
            "timestamp": datetime.now().isoformat(),
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "timeout", "stdout": "", "stderr": ""}
```

> `shell=True` + user input = RCE. That is the whole security story of this
> tool category. See section 6.

### Block B — Tool wrappers
Each tool is a small function that validates input, builds the command, runs it.

```python
def nmap_scan(target, scan_type="-sV", ports="", extra=""):
    if not is_valid_target(target):          # ALWAYS validate
        return {"error": "invalid target"}
    cmd = f"nmap {scan_type}"
    if ports:
        cmd += f" -p {shlex.quote(ports)}"
    cmd += f" {shlex.quote(target)} {extra}"
    return execute_command(cmd)
```

### Block C — MCP interface
Expose those wrappers to an LLM using FastMCP (Python) so an agent can call
them as tools.

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("my-security-tools")

@mcp.tool()
def nmap_scan_tool(target: str, scan_type: str = "-sV") -> dict:
    """Run an Nmap scan against a target."""
    return nmap_scan(target, scan_type)

if __name__ == "__main__":
    mcp.run()
```

---

## 2. Full technology stack

| Layer | Technology | Why |
|---|---|---|
| Language | **Python 3.10+** | Ecosystem for security tooling |
| MCP server | **FastMCP** / `mcp` package | Agent integration (Claude, Cursor, etc.) |
| REST layer | **Flask** / FastAPI | Decouple tool execution from MCP client |
| Process control | `subprocess`, `psutil`, `signal` | Run/monitor/kill tools |
| Concurrency | `threading`, `asyncio`, `aiohttp` | Non-blocking scans |
| Caching | `functools.lru_cache` / Redis | Avoid re-running identical scans |
| Parsing | `json`, `re`, `BeautifulSoup` | Normalize tool output |
| Sandboxing | **Docker**, `firejail`, seccomp | Isolate execution |
| Config/secret | `os.environ`, Vault | Keys, not hardcoded |

**Optional / advanced**
- `pydantic` — request/response validation
- `celery` + Redis — distributed job queue for long scans
- OpenAPI / Swagger — self-documenting REST API
- PostgreSQL/SQLite — store scan history, findings

---

## 3. Skills you must combine

This is the key point: it's a **multi-domain** tool. You need a layer of each.

### 3.1 Software engineering (foundation — non-negotiable)
- Python: functions, classes, exceptions, type hints, packaging.
- REST API design: routes, status codes, JSON schemas, idempotency.
- Async/concurrency: threads vs asyncio, avoiding deadlocks, timeouts.
- Git, testing (pytest), logging, error handling.
- CLI design and argument parsing (`argparse`).

### 3.2 AI / LLM integration
- **MCP protocol** — how tools are described and invoked by agents.
- Tool-schema design: clear names, typed params, good docstrings (the LLM reads them).
- Prompt engineering and **prompt-injection awareness**.
- Token/context limits; returning tool output in a digestible form.
- (Optional) using an LLM for tool selection / parameter optimization.

### 3.3 Cybersecurity / offensive security
- Recon workflow: subdomain enum -> port scan -> service detection -> vuln scan.
- Familiarity with the actual tools: nmap, httpx, nuclei, ffuf, sqlmap, hydra, etc.
- Understanding of the vuln classes you're automating (SQLi, XSS, SSRF, RCE...).
- Legal scope: authorization, rules of engagement, bug-bounty scope.
- **Defensive mindset**: how to build the automation without becoming a weapon.

### 3.4 Systems & networking
- Linux internals, processes, signals, file permissions.
- Networking: TCP/IP, DNS, HTTP/HTTPS, proxies.
- Shell/command construction and escaping (`shlex`).
- Containerization (Docker) for safe, reproducible environments.

### 3.5 Security engineering (the part most people skip)
- Authentication & authorization for the API.
- Input validation and command-injection prevention.
- Sandboxing / least privilege (never run as root on the host).
- Secrets management, audit logging.
- Rate limiting and resource caps.

---

## 4. Background knowledge (prerequisites)

You do **not** need a degree, but you do need these basics first:

1. **Comfortable programming** — you can build a small Flask/FastAPI app
   without following a tutorial line-by-line.
2. **Linux user skills** — navigate, install, write shell scripts, read logs.
3. **Networking fundamentals** — understand what a port, service, and HTTP
   request are.
4. **Security fundamentals** — OWASP Top 10, the phases of a pentest.
5. **How LLM agents call tools** — read the MCP spec and a demo server.

If any are missing, they are the prerequisite, not the project.

---

## 5. Build roadmap (phases)

**Phase 0 — Environment**
- Python venv, Docker, the security tools installed in an isolated VM.
- Never install this on your daily machine as root.

**Phase 1 — Minimal viable version**
- One script, 3-5 tool wrappers, `execute_command`, hardcoded.
- Prove you can run nmap and return JSON.

**Phase 2 — API layer**
- Wrap it in Flask with one endpoint per tool (`POST /api/tools/nmap`).
- Add input validation and a health endpoint.

**Phase 3 — MCP layer**
- Add `hexstrike_mcp.py` with FastMCP tools that call the API.
- Register it in Claude Desktop / Cursor config. Test end-to-end.

**Phase 4 — Orchestration**
- Tool-selection logic (heuristics or LLM).
- Parameter templates per target type.
- Caching, retries, alternative-tool fallback.

**Phase 5 — Safety & hardening**
- API auth (token), command allowlist, sandbox, resource limits.
- Audit logging of every command executed.

**Phase 6 — Scale**
- Async execution + job queue, result store, dashboards.

---

## 6. Security you MUST add (the original skips this)

The reference tool is an **unauthenticated remote shell** that binds `0.0.0.0`
and uses `shell=True` on user input. If you build this, do not copy that.

Minimum you should implement:
- **Auth** on every endpoint (API key / JWT). No anonymous tool execution.
- **Bind to localhost** by default; expose only behind a proxy with TLS.
- **Allowlist commands** — never pass raw strings to a shell.
- **Validate/escape** all inputs (`shlex.quote`, regex-validate targets).
- **Sandbox** — run tools in a container/firejail with dropped capabilities.
- **Least privilege** — never run the server as root on the host.
- **Resource limits** — CPU/memory/time caps per scan.
- **Audit log** — record who ran what, when, against what target.
- **Authorization guardrails** — target consent/scope checks, rate limits.

Golden rule: an LLM with shell access is a prompt-injection target. Assume the
agent can be convinced to run anything, and design so "anything" is bounded.

---

## 7. Learning resources

- MCP spec + Python SDK: `modelcontextprotocol` (official docs, FastMCP).
- Flask / FastAPI official tutorials (build one API first).
- OWASP Top 10 and the Web Security Testing Guide (WSTG).
- Actual tool docs: nmap book, ProjectDiscovery (nuclei/httpx), sqlmap wiki.
- Docker docs: images, networking, `--cap-drop`, read-only filesystems.

---

## 8. Skill checklist (self-assessment)

- [ ] Python: OOP, exceptions, type hints, venv, packaging
- [ ] Built and tested a REST API (Flask/FastAPI)
- [ ] Understand async vs threads and timeouts
- [ ] Can run and parse output of nmap/nuclei/ffuf
- [ ] Understand MCP and have registered a server with an agent
- [ ] Know the pentest phases and OWASP Top 10
- [ ] Can build a Docker image and run an isolated container
- [ ] Implemented auth + input validation on an API
- [ ] Know why `shell=True` is dangerous and how to avoid it
- [ ] Understand prompt injection and its impact on tool-using agents

When most of these are checked, you can build this tool type — safely.
