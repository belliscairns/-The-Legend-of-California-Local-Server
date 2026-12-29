"""FAESGCMHandlerComponent packet framing for the local DS.

Recovered from project-status/04-network-protocol/PACKET_FRAMING.md (SEEN disassembly) and
docs/PROTOCOL_NETWORK.md. The stock client ALWAYS loads the AES-GCM handler
component, so every datagram carries a leading marker byte once the component is
present:

  byte[0] == 0x00  -> UNENCRYPTED: the rest of the datagram is the plain NetConnection
                     packet. The client accepts this with NO key check
                     (SEEN Incoming 0x149F46332 -> 0x149F466BA: byte0==0 skips 8 bits).
  byte[0] != 0x00  -> ENCRYPTED: byte-aligned  IV[12] | Tag[16] | Ciphertext[n].
                     IV byte 0 is the non-zero discriminator. Needs the shared key.

Because the plaintext marker is accepted with no key, a LOCAL server can run a fully
UNENCRYPTED join; the encrypted path is implemented only if `cryptography` is present
(it is not required, and the exact IV/tag handling for the encrypted path is
PENDING-DECOMP against AESGCMComponent RVA 0x9F46300).

This module operates on the byte-aligned datagram buffer. The bit-level marker that
ds/unreal/packet.py already writes/strips inline is the same 0x00 byte; this module
is the standalone component form (clean encode/decode) plus the encrypted path.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

PLAIN_MARKER = 0x00
IV_LEN = 12          # SEEN 0x149F4689A
TAG_LEN = 16         # SEEN 0x149F469AF

try:  # optional: only needed for the ENCRYPTED path
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM as _AESGCM  # type: ignore
    _HAVE_CRYPTO = True
except Exception:  # pragma: no cover - env without cryptography
    _AESGCM = None
    _HAVE_CRYPTO = False


class AESGCMError(ValueError):
    pass


@dataclass
class AESGCMComponent:
    """Minimal AES-GCM handler component.

    key: 32-byte AES-256 key, or None for the plaintext (0x00-marker) path.
    """
    key: Optional[bytes] = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.key is not None and len(self.key) != 32:
            # "SetEncryptionData. NewKey is not %d bytes long" (0xda4adf0)
            raise AESGCMError("encryption key must be 32 bytes, got %d" % len(self.key))

    @property
    def encrypting(self) -> bool:
        return self.key is not None

    # --- outgoing: wrap a byte-aligned NetConnection packet for the wire ---
    def outgoing(self, packet: bytes, *, iv: Optional[bytes] = None) -> bytes:
        if not self.encrypting:
            return bytes([PLAIN_MARKER]) + packet
        if not _HAVE_CRYPTO:
            raise AESGCMError(
                "encrypted outgoing requires the 'cryptography' package (not installed); "
                "the local join uses the accepted plaintext path instead")
        if iv is None:
            iv = _nonzero_iv()
        if len(iv) != IV_LEN or iv[0] == 0:
            raise AESGCMError("IV must be %d bytes with a non-zero first byte" % IV_LEN)
        ct_tag = _AESGCM(self.key).encrypt(iv, packet, None)  # returns ciphertext||tag
        ciphertext, tag = ct_tag[:-TAG_LEN], ct_tag[-TAG_LEN:]
        return iv + tag + ciphertext  # wire order: IV | Tag | Ciphertext

    # --- incoming: unwrap a datagram from the wire ---
    def incoming(self, data: bytes) -> bytes:
        if not data:
            raise AESGCMError("empty datagram")
        if data[0] == PLAIN_MARKER:
            return data[1:]                       # plaintext: strip the marker
        # encrypted
        if not self.encrypting:
            # "byte[0]!=0 with no key -> drop" (SEEN W 0xda4aff0)
            raise AESGCMError("encrypted datagram but no key set -> drop")
        if not _HAVE_CRYPTO:
            raise AESGCMError("encrypted incoming requires the 'cryptography' package")
        if len(data) < IV_LEN + TAG_LEN + 1:
            raise AESGCMError("encrypted datagram too short")
        iv = data[:IV_LEN]
        tag = data[IV_LEN:IV_LEN + TAG_LEN]
        ciphertext = data[IV_LEN + TAG_LEN:]
        try:
            return _AESGCM(self.key).decrypt(iv, ciphertext + tag, None)
        except Exception as e:  # auth failure etc.
            raise AESGCMError("AES-GCM decrypt failed: %s" % e)


def _nonzero_iv() -> bytes:
    iv = bytearray(os.urandom(IV_LEN))
    if iv[0] == 0:
        iv[0] = 1
    return bytes(iv)
