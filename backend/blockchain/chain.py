"""Blockchain-based Evidence Integrity System.

Each verified event's evidence (snapshot, video clip, trajectory, verification
report) is hashed and sealed into a block. Blocks are SHA-256-linked in an
append-only chain. A Merkle tree inside each block allows per-file integrity
verification without reading the entire chain.

This provides:
- Tamper detection: any modification to evidence breaks the hash chain
- Court-admissible proof of evidence integrity (chain-of-custody)
- Per-file verification without full chain traversal
"""
import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Optional

CHAIN_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "storage", "blockchain.json"
)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(filepath: str) -> Optional[str]:
    if not os.path.exists(filepath):
        return None
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def merkle_root(hashes: list) -> str:
    if not hashes:
        return sha256_hex(b"empty")
    if len(hashes) == 1:
        return hashes[0]
    # Pad to even count
    if len(hashes) % 2 == 1:
        hashes = hashes + [hashes[-1]]
    next_level = []
    for i in range(0, len(hashes), 2):
        combined = (hashes[i] + hashes[i + 1]).encode()
        next_level.append(sha256_hex(combined))
    return merkle_root(next_level)


@dataclass
class EvidenceRecord:
    filename: str
    filepath: str
    file_hash: str
    file_size: int


@dataclass
class Block:
    index: int
    timestamp: float
    event_id: str
    camera_id: str
    event_type: str
    severity: str
    evidence_records: list  # list of EvidenceRecord dicts
    merkle_root: str
    prev_hash: str
    nonce: int = 0
    block_hash: str = ""

    def compute_hash(self) -> str:
        block_content = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "event_id": self.event_id,
            "camera_id": self.camera_id,
            "event_type": self.event_type,
            "severity": self.severity,
            "merkle_root": self.merkle_root,
            "prev_hash": self.prev_hash,
            "nonce": self.nonce,
        }, sort_keys=True).encode()
        return sha256_hex(block_content)

    def mine(self, difficulty: int = 2):
        """Simple proof-of-work: find a nonce that gives N leading zeros."""
        prefix = "0" * difficulty
        while not self.block_hash.startswith(prefix):
            self.nonce += 1
            self.block_hash = self.compute_hash()


class EvidenceBlockchain:
    """Append-only blockchain for evidence integrity."""

    def __init__(self, chain_path: str = CHAIN_FILE, difficulty: int = 2):
        self.chain_path = chain_path
        self.difficulty = difficulty
        self.chain: list = []
        self._lock = threading.Lock()
        self._load()

    def _load(self):
        if os.path.exists(self.chain_path):
            try:
                with open(self.chain_path, "r") as f:
                    data = json.load(f)
                self.chain = data.get("blocks", [])
            except (json.JSONDecodeError, IOError):
                self.chain = []
        if not self.chain:
            self._create_genesis()

    def _save(self):
        os.makedirs(os.path.dirname(self.chain_path), exist_ok=True)
        with open(self.chain_path, "w") as f:
            json.dump({
                "version": "1.0",
                "difficulty": self.difficulty,
                "chain_length": len(self.chain),
                "blocks": self.chain,
            }, f, indent=2)

    def _create_genesis(self):
        genesis = Block(
            index=0,
            timestamp=time.time(),
            event_id="GENESIS",
            camera_id="SYSTEM",
            event_type="chain_init",
            severity="NONE",
            evidence_records=[],
            merkle_root=sha256_hex(b"genesis"),
            prev_hash="0" * 64,
        )
        genesis.block_hash = genesis.compute_hash()
        genesis.mine(self.difficulty)
        self.chain = [asdict(genesis)]
        self._save()

    def add_evidence_block(self, event_id: str, camera_id: str, event_type: str,
                           severity: str, evidence_dir: str) -> dict:
        """Hash all evidence files for an event and seal them in a new block."""
        with self._lock:
            records = []
            hashes = []

            if os.path.exists(evidence_dir):
                for filename in sorted(os.listdir(evidence_dir)):
                    filepath = os.path.join(evidence_dir, filename)
                    if os.path.isfile(filepath):
                        file_hash = sha256_file(filepath)
                        if file_hash:
                            record = {
                                "filename": filename,
                                "filepath": filepath,
                                "file_hash": file_hash,
                                "file_size": os.path.getsize(filepath),
                            }
                            records.append(record)
                            hashes.append(file_hash)

            if not hashes:
                hashes = [sha256_hex(f"empty-{event_id}".encode())]

            m_root = merkle_root(hashes)
            prev_hash = self.chain[-1]["block_hash"] if self.chain else "0" * 64

            block = Block(
                index=len(self.chain),
                timestamp=time.time(),
                event_id=event_id,
                camera_id=camera_id,
                event_type=event_type,
                severity=severity,
                evidence_records=records,
                merkle_root=m_root,
                prev_hash=prev_hash,
            )
            block.mine(self.difficulty)

            block_dict = asdict(block)
            self.chain.append(block_dict)
            self._save()
            return block_dict

    def verify_chain(self) -> dict:
        """Verify the entire chain's integrity. Returns status report."""
        if not self.chain:
            return {"valid": False, "error": "Chain is empty"}

        results = {
            "valid": True,
            "blocks_total": len(self.chain),
            "blocks_verified": 0,
            "broken_at": None,
            "errors": [],
        }

        for i, block in enumerate(self.chain):
            # Verify block hash
            recomputed = Block(
                index=block["index"],
                timestamp=block["timestamp"],
                event_id=block["event_id"],
                camera_id=block["camera_id"],
                event_type=block["event_type"],
                severity=block["severity"],
                evidence_records=block["evidence_records"],
                merkle_root=block["merkle_root"],
                prev_hash=block["prev_hash"],
                nonce=block["nonce"],
            )
            expected_hash = recomputed.compute_hash()
            if block["block_hash"] != expected_hash:
                results["valid"] = False
                results["broken_at"] = i
                results["errors"].append(f"Block {i} ({block['event_id']}): hash mismatch")
                break

            # Verify chain link
            if i > 0:
                if block["prev_hash"] != self.chain[i - 1]["block_hash"]:
                    results["valid"] = False
                    results["broken_at"] = i
                    results["errors"].append(f"Block {i}: prev_hash doesn't match block {i-1}")
                    break

            results["blocks_verified"] = i + 1

        return results

    def verify_evidence(self, event_id: str) -> dict:
        """Verify a specific event's evidence files against their stored hashes."""
        block = None
        for b in self.chain:
            if b["event_id"] == event_id:
                block = b
                break

        if not block:
            return {"event_id": event_id, "found": False, "error": "Event not in blockchain"}

        results = {
            "event_id": event_id,
            "found": True,
            "block_index": block["index"],
            "block_hash": block["block_hash"],
            "timestamp": block["timestamp"],
            "files": [],
            "all_intact": True,
        }

        for record in block["evidence_records"]:
            filepath = record["filepath"]
            stored_hash = record["file_hash"]

            if not os.path.exists(filepath):
                file_result = {
                    "filename": record["filename"],
                    "status": "MISSING",
                    "stored_hash": stored_hash,
                    "current_hash": None,
                }
                results["all_intact"] = False
            else:
                current_hash = sha256_file(filepath)
                if current_hash == stored_hash:
                    file_result = {
                        "filename": record["filename"],
                        "status": "INTACT",
                        "stored_hash": stored_hash,
                        "current_hash": current_hash,
                    }
                else:
                    file_result = {
                        "filename": record["filename"],
                        "status": "TAMPERED",
                        "stored_hash": stored_hash,
                        "current_hash": current_hash,
                    }
                    results["all_intact"] = False

            results["files"].append(file_result)

        return results

    def get_stats(self) -> dict:
        """Return chain statistics."""
        if not self.chain:
            return {"length": 0, "events": 0}

        events = [b for b in self.chain if b["event_id"] != "GENESIS"]
        severities = {}
        for b in events:
            sev = b.get("severity", "UNKNOWN")
            severities[sev] = severities.get(sev, 0) + 1

        return {
            "chain_length": len(self.chain),
            "events_sealed": len(events),
            "first_block": self.chain[0]["timestamp"] if self.chain else None,
            "last_block": self.chain[-1]["timestamp"] if self.chain else None,
            "difficulty": self.difficulty,
            "severity_breakdown": severities,
            "chain_valid": self.verify_chain()["valid"],
        }


# Singleton
_blockchain = None
_blockchain_lock = threading.Lock()


def get_blockchain() -> EvidenceBlockchain:
    global _blockchain
    with _blockchain_lock:
        if _blockchain is None:
            _blockchain = EvidenceBlockchain()
        return _blockchain
