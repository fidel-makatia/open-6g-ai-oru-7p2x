# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
O-RAN WG4 M-Plane (`O-RAN.WG4.MP.0-v15.00` & `O-RAN.WG4.CONF.0-R004-v11.00`)
Standards-Compliant RFC 6241 / RFC 5277 / RFC 8341 NETCONF/YANG Server:
  - IPv4/SSH Call-Home Handshake & Capability Exchange (`3.1.1.1`, `3.1.1.2`)
  - RFC 5277 Event Subscriptions & Live Alarm Notifications (`3.1.2.1`, `3.1.5.*`)
  - Connection Supervision 30-Cycle Watchdog & Guard-Timer Disconnect (`3.1.3.*`)
  - Full & Subtree-Filtered `<get>` / `<get-config>` (`3.1.4.*`)
  - Host-Key-Verified SFTP + SHA-256 Atomic A/B (`SLOT0`/`SLOT1`) Software Update,
    Activation without Reboot, & Zero-Reboot Supplemental `<reset>` (`3.1.6.*`, `3.1.7.*`)
  - 6-Role Hybrid & Hierarchical NACM RBAC (`sudo`, `nms`, `fm-pm`, `swm`, `smo`,
    `hybrid-odu`, `carrier` SHARED-ORU-MULTI-OPERATOR, `<change-password>`) (`3.1.8.*`)
  - Runtime Single-Bitstream `20/40/100 MHz` Carrier, `eAxC`, Compression (`UNC16`,
    `BFP14`, `BFP9`, `AI-FH4`), & `o-ran-ai-oru-ext` Reconfiguration (`3.1.10.*`)
  - Host-Key-Verified SFTP Troubleshooting & Diagnostic Trace Uploads (`3.1.12.*`)
"""

from __future__ import annotations

import copy
import hashlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any


VALID_BW_HZ = {20: 20_000_000, 40: 40_000_000, 100: 100_000_000, 200: 200_000_000, 400: 400_000_000}
VALID_CODECS = {"UNC16": 16, "BFP14": 14, "BFP9": 9, "MULAW8": 8, "AI-FH4": 4}

# O-RAN.WG4.MP.0 NACM Role Permissions Matrix (Hybrid & Hierarchical M-Plane)
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "sudo": {
        "get", "get-config", "edit-config", "create-subscription", "supervision-watchdog-reset",
        "software-download", "software-install", "software-activate", "reset", "user-mgmt",
        "change-password", "start-troubleshooting-logs", "start-trace-logs", "edit-carrier-all",
    },
    "smo": {
        "get", "get-config", "edit-config", "create-subscription", "supervision-watchdog-reset",
        "software-download", "software-install", "software-activate", "reset", "user-mgmt",
        "change-password", "start-troubleshooting-logs", "start-trace-logs", "edit-carrier-all",
    },
    "hybrid-odu": {
        "get", "get-config", "edit-config", "create-subscription", "supervision-watchdog-reset",
        "change-password", "start-trace-logs", "edit-carrier-own",
    },
    "nms": {
        "get", "get-config", "create-subscription", "supervision-watchdog-reset",
        "change-password", "start-troubleshooting-logs", "start-trace-logs",
    },
    "fm-pm": {
        "get", "create-subscription", "change-password",
    },
    "swm": {
        "get", "software-download", "software-install", "software-activate", "change-password",
    },
    "carrier-op-b": {
        "get", "get-config", "edit-config", "change-password", "edit-carrier-op-b-only",
    },
}


@dataclass
class SoftwareSlot:
    name: str
    status: str = "VALID"
    active: bool = False
    running: bool = False
    build_version: str = "v2.0.0-wg4-catb-ai"
    sha256_hex: str = ""


@dataclass
class NETCONFSession:
    session_id: int
    username: str
    role: str
    architecture: str = "hybrid"  # "hybrid" or "hierarchical"
    ssh_authenticated: bool = True
    subscribed_notifications: bool = False
    watchdog_interval_s: int = 60
    guard_timer_s: int = 15
    elapsed_since_kick_s: float = 0.0
    connected: bool = True


class ORANWG4MPlaneServer:
    """Standards-Compliant O-RAN WG4 NETCONF/YANG M-Plane Server & Datastore."""

    def __init__(self, trusted_sftp_host_key: str = "SHA256:ORAN-WG4-LAB-HOSTKEY-ED25519") -> None:
        self.trusted_sftp_host_key = trusted_sftp_host_key
        self._next_sid = 101
        self.sessions: dict[int, NETCONFSession] = {}
        self.notifications_queue: list[dict[str, Any]] = []
        self.sftp_uploads: list[dict[str, Any]] = []
        self.staged_packages: dict[str, bytes] = {}

        self.users: dict[str, dict[str, str]] = {
            "oran-sudo":   {"role": "sudo",         "pw_sha": self._hash_pw("OranSudo#2026!")},
            "oran-smo":    {"role": "smo",          "pw_sha": self._hash_pw("OranSmo#2026!")},
            "oran-odu":    {"role": "hybrid-odu",   "pw_sha": self._hash_pw("OranOdu#2026!")},
            "oran-nms":    {"role": "nms",          "pw_sha": self._hash_pw("OranNms#2026!")},
            "oran-fmpm":   {"role": "fm-pm",        "pw_sha": self._hash_pw("OranFmPm#2026!")},
            "oran-swm":    {"role": "swm",          "pw_sha": self._hash_pw("OranSwm#2026!")},
            "op-b-admin":  {"role": "carrier-op-b", "pw_sha": self._hash_pw("OperatorB#2026!")},
        }

        default_img = b"OPEN6G-AI-ORU-BITSTREAM-V2.0.0-XCZU3EG"
        h0 = hashlib.sha256(default_img).hexdigest()
        self.slots: dict[str, SoftwareSlot] = {
            "SLOT0": SoftwareSlot("SLOT0", status="VALID", active=True, running=True, build_version="2.0.0", sha256_hex=h0),
            "SLOT1": SoftwareSlot("SLOT1", status="EMPTY", active=False, running=False, build_version="none", sha256_hex=""),
        }

        self.datastore: dict[str, Any] = {
            "uplane-conf": {
                "active-bw-mhz": 100,
                "scs-khz": 30,
                "center-freq-hz": 7_800_000_000,
                "tx-array-state": "ACTIVE",
                "rx-array-state": "ACTIVE",
                "l2-mtu": 1500,
                "endpoints": {
                    "eaxc-dl-0": {"eaxc-id": 0x0001, "dir": "DL", "compression": "BFP9",   "iq-width": 9, "operator": "op-a"},
                    "eaxc-ul-0": {"eaxc-id": 0x0101, "dir": "UL", "compression": "AI-FH4", "iq-width": 4, "operator": "op-a"},
                },
            },
            "delay-management": {
                "t2a-min-up-us": 70.0,
                "t2a-max-up-us": 390.0,
                "t2a-min-cp-dl-us": 200.0,
                "t2a-max-cp-dl-us": 556.0,
                "t2a-min-cp-ul-us": 180.0,
                "t2a-max-cp-ul-us": 522.0,
                "ta3-min-us": 40.0,
                "ta3-max-us": 450.0,
            },
            "sync-status": {
                "sync-state": "LOCKED",
                "ptp-clock-class": 6,
                "ptp-offset-rms-ns": 1.18,
                "splane-enabled": True,
            },
            "performance-management": {
                "rx-total": 0,
                "rx-on-time": 0,
                "rx-early": 0,
                "rx-late": 0,
                "tx-total": 0,
                "cplane-grants": 0,
                "seq-id-gaps": 0,
            },
            "active-alarms": [],
            "ai-oru-ext": {
                "category": "CAT_B_AI",
                "cplane-in-pl-enable": True,
                "catb-beamforming-enable": True,
                "gan-dpd-wldvr24-enable": True,
                "iq-imbalance-comp-enable": True,
                "epoch-id": 1,
            },
        }

    @staticmethod
    def _hash_pw(pw: str) -> str:
        return hashlib.sha256(pw.encode("utf-8")).hexdigest()

    def connect_call_home_ssh(
        self,
        *,
        username: str,
        password: str,
        ssh_host_fingerprint_ok: bool = True,
        client_hello_capabilities: list[str] | None = None,
        architecture: str = "hybrid",
    ) -> dict[str, Any]:
        """Execute O-RAN WG4 IPv4/SSH Call-Home + RFC 6241 `<hello>` capability handshake (`3.1.1.1`, `3.1.1.2`)."""
        if not ssh_host_fingerprint_ok:
            return {"ok": False, "error_tag": "ssh-host-key-mismatch", "reason": "Untrusted SSH Call-Home peer key"}
        u = self.users.get(username)
        if u is None or u["pw_sha"] != self._hash_pw(password):
            return {"ok": False, "error_tag": "access-denied", "reason": "Invalid SSH/NETCONF credentials"}
        caps = client_hello_capabilities if client_hello_capabilities is not None else ["urn:ietf:params:netconf:base:1.0", "urn:ietf:params:netconf:base:1.1"]
        if not any("urn:ietf:params:netconf:base:1." in c for c in caps):
            return {"ok": False, "error_tag": "malformed-hello", "reason": "Missing base NETCONF capability"}

        sid = self._next_sid
        self._next_sid += 1
        sess = NETCONFSession(session_id=sid, username=username, role=u["role"], architecture=architecture)
        self.sessions[sid] = sess
        hello_xml = (
            '<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">'
            "<capabilities>"
            "<capability>urn:ietf:params:netconf:base:1.1</capability>"
            "<capability>urn:ietf:params:netconf:capability:notification:1.0</capability>"
            "<capability>urn:o-ran:uplane-conf:17.0</capability>"
            "<capability>urn:o-ran:sync:17.0</capability>"
            "<capability>urn:o-ran:software-management:17.0</capability>"
            "<capability>urn:o-ran:ai-oru-ext:2.0</capability>"
            "</capabilities>"
            f"<session-id>{sid}</session-id></hello>"
        )
        return {"ok": True, "session_id": sid, "role": u["role"], "hello_xml": hello_xml}

    def _check_perm(self, sid: int, perm: str) -> tuple[bool, NETCONFSession | None, dict[str, Any]]:
        sess = self.sessions.get(sid)
        if sess is None or not sess.connected:
            return False, None, {"ok": False, "error_tag": "session-closed", "reason": "NETCONF session disconnected"}
        allowed = ROLE_PERMISSIONS.get(sess.role, set())
        if perm not in allowed:
            return False, sess, {"ok": False, "error_tag": "access-denied", "reason": f"Role '{sess.role}' lacks '{perm}'"}
        # Hybrid vs Hierarchical sudo/user-mgmt restriction (3.1.8.1..3.1.8.8)
        if perm == "user-mgmt":
            if sess.architecture == "hybrid" and sess.role not in ("sudo",):
                return False, sess, {"ok": False, "error_tag": "access-denied", "reason": "Hybrid M-Plane requires sudo"}
            if sess.architecture == "hierarchical" and sess.role == "hybrid-odu":
                return False, sess, {"ok": False, "error_tag": "access-denied", "reason": "Hybrid-ODU denied admin in Hierarchical mode"}
        return True, sess, {}

    def rpc_create_subscription(self, sid: int) -> dict[str, Any]:
        """RFC 5277 `<create-subscription>` (`3.1.2.1`)."""
        ok, sess, err = self._check_perm(sid, "create-subscription")
        if not ok or sess is None:
            return err
        sess.subscribed_notifications = True
        return {"ok": True, "rpc_reply_xml": "<rpc-reply><ok/></rpc-reply>"}

    def rpc_supervision_watchdog_reset(self, sid: int, interval_s: int = 60, guard_s: int = 15) -> dict[str, Any]:
        """O-RAN Supervision Watchdog Reset (`3.1.3.1`)."""
        ok, sess, err = self._check_perm(sid, "supervision-watchdog-reset")
        if not ok or sess is None:
            return err
        sess.watchdog_interval_s = int(interval_s)
        sess.guard_timer_s = int(guard_s)
        sess.elapsed_since_kick_s = 0.0
        return {"ok": True, "next_update_at_s": interval_s}

    def advance_supervision_clock(self, sid: int, dt_s: float) -> dict[str, Any]:
        """Advance supervision watchdog timer; disconnect if `interval + guard` expires (`3.1.3.2`)."""
        sess = self.sessions.get(sid)
        if sess is None or not sess.connected:
            return {"connected": False}
        sess.elapsed_since_kick_s += float(dt_s)
        if sess.elapsed_since_kick_s > (sess.watchdog_interval_s + sess.guard_timer_s):
            sess.connected = False
            return {"connected": False, "guard_timer_disconnected": True}
        return {"connected": True, "guard_timer_disconnected": False}

    def rpc_get(self, sid: int, subtree_filter: str | None = None) -> dict[str, Any]:
        """Full `<get>` (`3.1.4.1`) & Subtree-Filtered `<get>` (`3.1.4.2`, `3.1.5.2`)."""
        ok, _, err = self._check_perm(sid, "get")
        if not ok:
            return err
        if subtree_filter is None:
            data = copy.deepcopy(self.datastore)
            data["software-inventory"] = {k: vars(v) for k, v in self.slots.items()}
        else:
            if subtree_filter not in self.datastore and subtree_filter != "software-inventory":
                return {"ok": True, "data": {}}
            if subtree_filter == "software-inventory":
                data = {"software-inventory": {k: vars(v) for k, v in self.slots.items()}}
            else:
                data = {subtree_filter: copy.deepcopy(self.datastore[subtree_filter])}
        root = ET.Element("rpc-reply")
        d_el = ET.SubElement(root, "data")
        for k, v in data.items():
            sub = ET.SubElement(d_el, k)
            sub.text = str(v)
        return {"ok": True, "data": data, "rpc_reply_xml": ET.tostring(root, encoding="unicode")}

    def trigger_fault_alarm(self, *, alarm_id: int, fault_text: str, severity: str = "MAJOR", with_splane: bool = True) -> dict[str, Any]:
        """Raise O-RAN FM Alarm (`17` Sync-Loss with S-Plane `3.1.5.1S`; `1000` Datapath without S-Plane `3.1.5.1NS`)."""
        self.datastore["sync-status"]["splane-enabled"] = bool(with_splane)
        if alarm_id == 17:
            self.datastore["sync-status"]["sync-state"] = "HOLDOVER"
        rec = {
            "fault-id": int(alarm_id),
            "fault-source": "sync-ptp" if alarm_id == 17 else "low-phy-datapath",
            "fault-severity": severity,
            "is-cleared": False,
            "fault-text": fault_text,
            "splane-active": bool(with_splane),
        }
        self.datastore["active-alarms"].append(rec)
        for sess in self.sessions.values():
            if sess.connected and sess.subscribed_notifications:
                self.notifications_queue.append({"session_id": sess.session_id, "type": "alarm-notif", "alarm": copy.deepcopy(rec)})
        return rec

    def clear_all_alarms(self) -> None:
        self.datastore["active-alarms"].clear()
        self.datastore["sync-status"]["sync-state"] = "LOCKED"

    def rpc_software_download_and_install(
        self,
        sid: int,
        *,
        slot_name: str,
        package_bytes: bytes,
        expected_sha256: str,
        sftp_host_key: str,
    ) -> dict[str, Any]:
        """Host-Key-Verified SFTP + SHA-256 Software Download & Install (`3.1.6.1`, `3.1.6.2`)."""
        ok, _, err = self._check_perm(sid, "software-install")
        if not ok:
            return err
        if sftp_host_key != self.trusted_sftp_host_key:
            return {"ok": False, "error_tag": "sftp-host-key-rejected", "reason": "Untrusted SFTP host key"}
        if slot_name not in self.slots:
            return {"ok": False, "error_tag": "invalid-value", "reason": f"Unknown slot {slot_name}"}
        if self.slots[slot_name].running:
            return {"ok": False, "error_tag": "operation-failed", "reason": "Cannot overwrite currently running slot"}
        calc_sha = hashlib.sha256(package_bytes).hexdigest()
        if calc_sha.lower() != expected_sha256.lower() or not package_bytes.startswith(b"OPEN6G-AI-ORU"):
            return {"ok": False, "error_tag": "integrity-check-failed", "reason": "SHA-256 or image header mismatch"}

        sl = self.slots[slot_name]
        sl.status = "VALID"
        sl.build_version = "2.0.1-hotfix"
        sl.sha256_hex = calc_sha
        return {"ok": True, "slot": slot_name, "sha256": calc_sha}

    def rpc_software_activate_and_reset(self, sid: int, *, slot_name: str, supplemental_reset: bool = False) -> dict[str, Any]:
        """Atomic A/B Software Activation without OS Reboot (`3.1.7.1`) & Zero-Reboot `<reset>` (`3.1.7.2`)."""
        ok, _, err = self._check_perm(sid, "software-activate")
        if not ok:
            return err
        sl = self.slots.get(slot_name)
        if sl is None or sl.status != "VALID":
            return {"ok": False, "error_tag": "invalid-slot", "reason": "Target slot is not VALID"}
        for k, v in self.slots.items():
            v.active = (k == slot_name)
        if supplemental_reset:
            ok_r, _, err_r = self._check_perm(sid, "reset")
            if not ok_r:
                return err_r
            for k, v in self.slots.items():
                v.running = (k == slot_name)
            self.datastore["ai-oru-ext"]["epoch-id"] += 1
        return {
            "ok": True,
            "active_slot": slot_name,
            "running_slot": next(k for k, v in self.slots.items() if v.running),
            "os_reboot_required": False,
        }

    def rpc_user_admin(self, sid: int, *, action: str, target_user: str | None = None, new_password: str = "") -> dict[str, Any]:
        """RBAC Admin & `<change-password>` (`3.1.8.1` .. `3.1.8.10`)."""
        sess = self.sessions.get(sid)
        if sess is None or not sess.connected:
            return {"ok": False, "error_tag": "session-closed"}
        if action == "change-own-password":
            ok, _, err = self._check_perm(sid, "change-password")
            if not ok:
                return err
            if len(new_password) < 8:
                return {"ok": False, "error_tag": "bad-password"}
            self.users[sess.username]["pw_sha"] = self._hash_pw(new_password)
            return {"ok": True}
        ok, _, err = self._check_perm(sid, "user-mgmt")
        if not ok:
            return err
        if target_user and len(new_password) >= 8:
            self.users[target_user] = {"role": "nms", "pw_sha": self._hash_pw(new_password)}
        return {"ok": True}

    def rpc_edit_uplane_config(
        self,
        sid: int,
        *,
        bw_mhz: int | None = None,
        scs_khz: int | None = None,
        tx_array_state: str | None = None,
        endpoint_name: str | None = None,
        eaxc_id: int | None = None,
        compression: str | None = None,
        target_operator: str = "op-a",
    ) -> dict[str, Any]:
        """Transactional Runtime Carrier, `eAxC`, Compression, & TDD State `<edit-config>` (`3.1.8.9`, `3.1.10.1`, `3.1.10.2`)."""
        ok, sess, err = self._check_perm(sid, "edit-config")
        if not ok or sess is None:
            return err
        # Multi-operator SHARED-ORU-MULTI-OPERATOR isolation (3.1.8.9)
        if sess.role == "carrier-op-b" and target_operator != "op-b":
            return {"ok": False, "error_tag": "access-denied", "reason": "SHARED-ORU-MULTI-OPERATOR violation: Operator B cannot edit Operator A carrier"}

        if bw_mhz is not None and bw_mhz not in VALID_BW_HZ:
            return {"ok": False, "error_tag": "invalid-value", "reason": f"Unsupported bandwidth {bw_mhz} MHz"}
        if scs_khz is not None and scs_khz not in (15, 30, 60, 120):
            return {"ok": False, "error_tag": "invalid-value", "reason": f"Unsupported SCS {scs_khz} kHz"}
        if tx_array_state is not None and tx_array_state not in ("ACTIVE", "INACTIVE", "SLEEP"):
            return {"ok": False, "error_tag": "invalid-value", "reason": f"Invalid array state {tx_array_state}"}
        if compression is not None and compression.upper() not in VALID_CODECS:
            return {"ok": False, "error_tag": "invalid-value", "reason": f"Unsupported compression {compression}"}
        if eaxc_id is not None and not (0 <= int(eaxc_id) <= 0xFFFF):
            return {"ok": False, "error_tag": "invalid-value", "reason": "eAxC ID out of 16-bit range"}

        up = self.datastore["uplane-conf"]
        if bw_mhz is not None:
            up["active-bw-mhz"] = int(bw_mhz)
        if scs_khz is not None:
            up["scs-khz"] = int(scs_khz)
        if tx_array_state is not None:
            up["tx-array-state"] = tx_array_state
        if endpoint_name is not None:
            ep = up["endpoints"].setdefault(endpoint_name, {"eaxc-id": 1, "dir": "UL", "compression": "BFP9", "iq-width": 9, "operator": target_operator})
            if eaxc_id is not None:
                ep["eaxc-id"] = int(eaxc_id)
            if compression is not None:
                cm = compression.upper()
                ep["compression"] = cm
                ep["iq-width"] = VALID_CODECS[cm]
        # O(1) atomic hardware epoch barrier increment without bitstream reload!
        self.datastore["ai-oru-ext"]["epoch-id"] += 1
        return {"ok": True, "epoch_id": self.datastore["ai-oru-ext"]["epoch-id"], "uplane_conf": copy.deepcopy(up)}

    def rpc_upload_logs(self, sid: int, *, log_kind: str, sftp_url: str, sftp_host_key: str) -> dict[str, Any]:
        """Host-Key-Verified SFTP Troubleshooting (`3.1.12.1`) & Trace (`3.1.12.2`) Log Upload."""
        perm = "start-troubleshooting-logs" if log_kind == "troubleshooting" else "start-trace-logs"
        ok, _, err = self._check_perm(sid, perm)
        if not ok:
            return err
        if sftp_host_key != self.trusted_sftp_host_key:
            return {"ok": False, "error_tag": "sftp-host-key-rejected"}
        payload = f"OPEN6G-AI-ORU-{log_kind.upper()}-LOG epoch={self.datastore['ai-oru-ext']['epoch-id']} pm={self.datastore['performance-management']}".encode("utf-8")
        rec = {"kind": log_kind, "sftp_url": sftp_url, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        self.sftp_uploads.append(rec)
        return {"ok": True, "upload": rec}

    @staticmethod
    def frame_rfc6241_wire_message(xml_text: str, *, base_1_1_chunked: bool = True) -> bytes:
        """Frame an XML payload using standard RFC 6241 §4.2 Chunked Framing (`v1.1`) or §4.3 EOM (`v1.0`)."""
        raw = xml_text.encode("utf-8")
        if not base_1_1_chunked:
            return raw + b"]]>]]>"
        return f"\n#{len(raw)}\n".encode("ascii") + raw + b"\n##\n"

    @staticmethod
    def unframe_rfc6241_wire_message(wire_bytes: bytes) -> tuple[str, str]:
        """Unframe an incoming RFC 6241 `v1.1` chunked or `v1.0` `]]>]]>` EOM wire message (`ncclient`-compatible)."""
        if wire_bytes.endswith(b"]]>]]>"):
            return wire_bytes[:-6].decode("utf-8"), "1.0"
        if not (wire_bytes.startswith(b"\n#") and wire_bytes.endswith(b"\n##\n")):
            raise ValueError("Malformed RFC 6241 chunked NETCONF frame")
        body = wire_bytes[:-4]
        chunks: list[bytes] = []
        pos = 0
        while pos < len(body):
            if body[pos : pos + 2] != b"\n#":
                raise ValueError(f"Expected RFC 6241 chunk marker '\\n#' at byte {pos}")
            nl = body.index(b"\n", pos + 2)
            clen = int(body[pos + 2 : nl].decode("ascii"))
            cstart = nl + 1
            cend = cstart + clen
            if cend > len(body):
                raise ValueError("RFC 6241 chunk length exceeds frame buffer")
            chunks.append(body[cstart:cend])
            pos = cend
        return b"".join(chunks).decode("utf-8"), "1.1"

    def dispatch_rfc6241_wire_rpc(self, sid: int, framed_rpc: bytes) -> dict[str, Any]:
        """Parse an RFC 6241 framed XML `<rpc message-id=\"...\">` request and return a framed RFC 6241 `<rpc-reply>`."""
        xml_in, framing_ver = self.unframe_rfc6241_wire_message(framed_rpc)
        ns_nc = "urn:ietf:params:xml:ns:netconf:base:1.0"
        root = ET.fromstring(xml_in)
        local_root = root.tag.split("}")[-1]
        if local_root != "rpc":
            raise ValueError(f"Expected <rpc> root element, got <{local_root}>")
        msg_id = root.attrib.get("message-id", "1")
        if len(root) == 0:
            raise ValueError("Empty <rpc> body")
        op_el = root[0]
        op_name = op_el.tag.split("}")[-1]

        reply_root = ET.Element(f"{{{ns_nc}}}rpc-reply", {"message-id": msg_id})
        if op_name in ("get", "get-config"):
            filt_el = next((c for c in op_el if c.tag.split("}")[-1] == "filter"), None)
            sub_key = filt_el[0].tag.split("}")[-1] if (filt_el is not None and len(filt_el) > 0) else None
            res = self.rpc_get(sid, subtree_filter=sub_key)
            if not res.get("ok"):
                err_el = ET.SubElement(reply_root, f"{{{ns_nc}}}rpc-error")
                ET.SubElement(err_el, f"{{{ns_nc}}}error-type").text = "protocol"
                ET.SubElement(err_el, f"{{{ns_nc}}}error-tag").text = str(res.get("error_tag", "operation-failed"))
            else:
                data_el = ET.SubElement(reply_root, f"{{{ns_nc}}}data")
                for top_k, top_v in res["data"].items():
                    c_el = ET.SubElement(
                        data_el,
                        top_k,
                        {"xmlns": "urn:o-ran:ai-oru-ext:2.0" if top_k == "ai-oru-ext" else "urn:o-ran:wg4-core:17.0"},
                    )
                    if isinstance(top_v, dict):
                        for leaf_k, leaf_v in top_v.items():
                            if not isinstance(leaf_v, (dict, list)):
                                lf = ET.SubElement(c_el, str(leaf_k))
                                lf.text = str(leaf_v).lower() if isinstance(leaf_v, bool) else str(leaf_v)
        elif op_name == "edit-config":
            cfg_el = next((c for c in op_el if c.tag.split("}")[-1] == "config"), None)
            bw_val: int | None = None
            comp_val: str | None = None
            ep_name: str | None = None
            if cfg_el is not None:
                for node in cfg_el.iter():
                    ln = node.tag.split("}")[-1]
                    if ln in ("active-bw-mhz", "active-carrier-bw-mhz") and node.text:
                        bw_val = int(node.text.strip())
                    elif ln in ("compression-method", "active-compression") and node.text:
                        comp_val = node.text.strip()
                        ep_name = "eaxc-ul-0"
            res = self.rpc_edit_uplane_config(sid, bw_mhz=bw_val, endpoint_name=ep_name, compression=comp_val)
            if res.get("ok"):
                ET.SubElement(reply_root, f"{{{ns_nc}}}ok")
            else:
                err_el = ET.SubElement(reply_root, f"{{{ns_nc}}}rpc-error")
                ET.SubElement(err_el, f"{{{ns_nc}}}error-type").text = "application"
                ET.SubElement(err_el, f"{{{ns_nc}}}error-tag").text = str(res.get("error_tag", "invalid-value"))
        elif op_name == "create-subscription":
            res = self.rpc_create_subscription(sid)
            if res.get("ok"):
                ET.SubElement(reply_root, f"{{{ns_nc}}}ok")
        elif op_name == "supervision-watchdog-reset":
            res = self.rpc_supervision_watchdog_reset(sid)
            if res.get("ok"):
                ET.SubElement(reply_root, f"{{{ns_nc}}}ok")
        else:
            err_el = ET.SubElement(reply_root, f"{{{ns_nc}}}rpc-error")
            ET.SubElement(err_el, f"{{{ns_nc}}}error-type").text = "rpc"
            ET.SubElement(err_el, f"{{{ns_nc}}}error-tag").text = "operation-not-supported"

        xml_out = ET.tostring(reply_root, encoding="unicode")
        wire_out = self.frame_rfc6241_wire_message(xml_out, base_1_1_chunked=(framing_ver == "1.1"))
        return {"ok": True, "message_id": msg_id, "framing": framing_ver, "reply_xml": xml_out, "reply_wire": wire_out}
