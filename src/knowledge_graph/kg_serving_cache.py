#!/usr/bin/env python3
"""Shared Memory Serving Cache Hydrator (`kg_serving_cache.py` v1.6.0).

Role:
  Atomic, Symlink-Safe Knowledge Graph Serving Cache Manager (`src/knowledge_graph/kg_serving_cache.py`).

Purpose:
  Synchronizes the persistent Knowledge Graph JSON and OKF v0.3 (`kb/`) concept dossiers
  into the portable warm serving cache (`resolve_kg_warm_cache_path()`, falling back from
  `/dev/shm` to `/var/tmp` in constrained containers). Enforces process-reentrant `RLock`
  plus POSIX `fcntl.flock` advisory locking with symlink-preserving atomic `os.replace`
  (`FIX-CACHE`), and filters out provisional (`status == 'PROVISIONAL'`) and decayed
  (`decayed_confidence < 0.15`) `steer:*` preference nodes.

How It Is Used:
  - Imported by `init_knowledge_graph.py`, `dreaming_engine.py`, and `kg_pre_invocation_hook.py`.
  - Direct invocation: `PYTHONDONTWRITEBYTECODE=1 python3 -B src/knowledge_graph/kg_serving_cache.py`.
"""
import contextlib
import json
import os
import sys
import tempfile
import threading
import time
from typing import Any, Dict, Iterator, List, Optional

fcntl: Any
try:
    import fcntl as _fcntl
    fcntl = _fcntl
except ImportError:  # Windows fallback
    fcntl = None

sys.dont_write_bytecode = True

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

try:
    from utils.runtime_paths import resolve_kg_warm_cache_path
    WARM_CACHE_PATH = str(resolve_kg_warm_cache_path())
except Exception:
    WARM_CACHE_PATH = os.environ.get(
        "KG_WARM_CACHE_PATH",
        "/dev/shm/agw_kg_warm_cache.json" if os.path.exists("/dev/shm") else "/tmp/agw_kg_warm_cache.json",
    )

STEER_SERVING_CONFIDENCE_FLOOR = 0.15
_PATH_RLOCKS_GUARD = threading.Lock()
_PATH_RLOCKS: Dict[str, threading.RLock] = {}


def _get_path_rlock(lock_path: str) -> threading.RLock:
    with _PATH_RLOCKS_GUARD:
        lk = _PATH_RLOCKS.get(lock_path)
        if lk is None:
            lk = threading.RLock()
            _PATH_RLOCKS[lock_path] = lk
        return lk


def _resolve_symlink_target(target_path: str) -> str:
    """Resolves symlinks so atomic os.replace updates the real target without destroying symlinks."""
    if os.path.islink(target_path):
        return os.path.realpath(target_path)
    return os.path.abspath(target_path)


def _lock_path(target_path: str) -> str:
    real_target = _resolve_symlink_target(target_path)
    return f"{real_target}.lock"


@contextlib.contextmanager
def kg_write_lock(target_path: str) -> Iterator[None]:
    """Exclusive, symlink-safe, process-reentrant RLock + POSIX flock advisory lock."""
    lp = _lock_path(target_path)
    os.makedirs(os.path.dirname(lp) or ".", exist_ok=True)
    rlock = _get_path_rlock(lp)
    with rlock:
        fh = None
        try:
            fh = open(lp, "a+", encoding="utf-8")
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            if fh is not None:
                try:
                    if fcntl is not None:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                finally:
                    fh.close()


def atomic_write_json(target_path: str, payload: Dict[str, Any], indent: Optional[int] = None) -> str:
    """Atomically writes JSON to target_path while preserving symlinks via tmp + fsync + os.replace."""
    real_target = _resolve_symlink_target(target_path)
    target_dir = os.path.dirname(real_target) or "."
    os.makedirs(target_dir, exist_ok=True)
    temp_name = ""
    try:
        with tempfile.NamedTemporaryFile("w", dir=target_dir, delete=False, encoding="utf-8") as tf:
            json.dump(payload, tf, indent=indent)
            tf.flush()
            try:
                os.fsync(tf.fileno())
            except OSError:
                pass
            temp_name = tf.name
        os.replace(temp_name, real_target)
        return real_target
    except Exception:
        if temp_name and os.path.exists(temp_name):
            try:
                os.unlink(temp_name)
            except OSError:
                pass
        raise


def filter_servable_nodes(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Filters out provisional or decayed steer:* nodes before warming the serving cache."""
    servable: List[Dict[str, Any]] = []
    for n in nodes:
        nid = str(n.get("id", ""))
        if nid.startswith("steer:"):
            props = n.get("properties") or {}
            if props.get("status") == "PROVISIONAL" or props.get("active") is False:
                continue
            decayed = float(props.get("decayed_confidence", props.get("confidence", 1.0)))
            if decayed < STEER_SERVING_CONFIDENCE_FLOOR:
                continue
        servable.append(n)
    return servable


def hydrate_serving_cache(graph_path: str, cache_path: str = WARM_CACHE_PATH) -> Dict[str, Any]:
    """Atomically writes the unified serving cache from graph_path under symlink-safe flock+RLock."""
    cache_path = cache_path or os.environ.get("KG_WARM_CACHE_PATH", WARM_CACHE_PATH)
    if not os.path.exists(graph_path):
        return {"status": "missing_source", "graph_path": graph_path}

    with open(graph_path, "r", encoding="utf-8") as f:
        graph = json.load(f)

    raw_nodes = graph.get("nodes", [])
    servable_nodes = filter_servable_nodes(raw_nodes)
    edges = graph.get("edges", [])

    entities_map: Dict[str, Any] = {}
    if isinstance(graph.get("entities"), dict):
        entities_map.update(graph["entities"])
    for n in servable_nodes:
        nid = str(n.get("id") or "")
        if nid and nid not in entities_map:
            entities_map[nid] = n

    warm_data = {
        "version": graph.get("version", "2.0-OKF-v0.3"),
        "okf_version": str(graph.get("okf_version") or "0.3"),
        "updated_at": time.time(),
        "warmed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "nodes_count": len(servable_nodes),
        "edges_count": len(edges),
        "nodes": servable_nodes,
        "entities": entities_map,
        "edges": edges,
    }

    with kg_write_lock(cache_path):
        atomic_write_json(cache_path, warm_data)

    return {
        "status": "ok",
        "cache_path": cache_path,
        "nodes_count": len(warm_data["nodes"]),
        "filtered_out_count": len(raw_nodes) - len(servable_nodes),
        "edges_count": len(warm_data["edges"]),
    }


if __name__ == "__main__":
    from knowledge_graph.kg_decay_link_predictor import find_active_graph_path
    res = hydrate_serving_cache(find_active_graph_path())
    print(json.dumps(res, indent=2))
