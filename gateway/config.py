"""Gateway configuration.

All values are for a LOCAL, loopback-only setup.

Bind: ws://127.0.0.1:5100/ws-proto. This is also the client's BUILT-IN default
GatewayUrl (exe string RVA 0xd7ac738). The path must end in /ws-proto; the
legacy JSON /ws endpoint is rejected by the client (0xd7ac7c0).

Client knob (only matters on the REAL online branch, see below):
    [/Script/AltaGame.AltaOnlineConfig]
    GatewayUrl=ws://127.0.0.1:5100/ws-proto
It goes in Alta/Saved/Config/WindowsClient/Engine.ini, or simply stays unset,
since the built-in default is already this URL. The client logs the value it
loaded as "AltaOnlineConfig loaded: MaxSearchResults=%d, GatewayUrl=%s" (0xd7ac8e0).

Reaching the gateway (IMPORTANT, project-status/06-gateway-login/EOS_GATE.md §1-3):
  * With the NULL online subsystem (the default local setup) the client logs
    "Running with NULL/NONE online subsystem, AltaOnlinePlatformClient will be a
    mock" and builds UAltaMockClient. That mock NEVER opens a gateway socket,
    whatever GatewayUrl says.
  * The real platform client connects only after a genuine EOS Connect login
    returns an ID token (OnEOSLoginComplete -> ConnectToGateway). This project
    does not bypass or fake that.
  So this gateway is correct and ready, but the stock client does not reach it
  in a local/offline setup. See project-status/old/server-browser/SERVER_BROWSER_LOCAL_ROW_IMPL_STATUS.md for
  the fallback that is in place.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ServerEntry:
    """The single ServerEntryProto returned for server_query (C23 -> S22).
    Its defaults pass every client-side reject filter (BROWSER_VISIBILITY.md
    §2): non-empty name, address and epoch, and version_hash 0, which skips
    the client's hash compare."""
    server_id: str = "local-0001"
    server_name: str = "Local"
    map_name: str = "AltaCalifornia"
    server_address: str = "127.0.0.1:7777"
    epoch_id_hex: str = "00000000000000000000000000000001"
    version_hash: int = 0           # 0 always passes the client filter
    player_count: int = 0
    max_players: int = 4
    is_official: bool = False
    server_qos_json: str = ""       # schema UNKNOWN; empty is accepted (not filtered)
    voice_chat: bool = False        # ServerCapabilitiesProto.voice_chat (message always present)
    is_full: bool = False
    recommended: bool = False


@dataclass
class GatewayConfig:
    host: str = "127.0.0.1"         # loopback only; never bind a public interface
    port: int = 5100
    path: str = "/ws-proto"
    protocol_version: int = 1       # SEEN at RVA 0x538D238
    # auth_ack identity echoed back to the client
    namespace: str = "alta"
    # A local gateway hands out an opaque token; the client only stores it.
    token: str = "local-dev-token"

    # EOS deployment id echoed in AuthAck.eos_deployment_id (field 7). The client
    # compares this against its OWN configured EOSDeploymentId and FATAL-rejects a
    # mismatch (RVA 0x53891D0; SEEN-string "Gateway did not confirm the requested
    # EOS deployment." 0xcf09be0). It is NOT an Epic-signed check -- it is a plain
    # local string match, so for a loopback setup set this to the SAME arbitrary
    # value the client carries. The client's value comes from
    #   [/Script/AltaGame.AltaOnlineConfig] EOSDeploymentId=<value>
    # in Alta/Saved/Config/WindowsClient/Engine.ini, or the -EpicDeploymentIdOverride
    # command-line switch (0xd7ac570). This default is a local placeholder, not a
    # real Epic deployment id; change both sides together.
    eos_deployment_id: str = "local-deployment"

    # Session id echoed in AuthAck.session_id (field 6).
    session_id: str = "local-session"

    # 32-byte encryption token handed to the client in LoginReady.encryption_token
    # (the client logs it as "32 bytes"; PROTOCOL_GATEWAY.md §6). The client travels
    # to the DS carrying this; the DS (cc-5) must expect the SAME value. Encryption
    # is optional at the framing layer (AESGCM marker byte0==0 == plaintext, accepted
    # with no key), so for a plaintext join the exact bytes do not need to decrypt
    # anything -- but client and DS must still agree on them. NEVER log this value
    # (it is redacted in the wire log and must stay out of Git).
    encryption_token: bytes = bytes(range(32))  # 32 bytes; local placeholder key

    advertise: ServerEntry = field(default_factory=ServerEntry)
    verbose: bool = True
    # Wire log: one JSON line per WS message (ts, dir, case, len, request_id).
    # Payload contents are never written, so tokens cannot leak. Keep it local:
    # the folder must stay out of Git.
    log_dir: Path = Path(__file__).resolve().parent.parent / "logs"


CONFIG = GatewayConfig()
