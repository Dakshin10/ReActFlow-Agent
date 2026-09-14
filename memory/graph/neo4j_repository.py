"""
memory/graph/neo4j_repository.py
--------------------------------
Neo4j implementation of BaseGraphRepository for Vazhikaatti_AI.
Features connection pooling, parameterized Cypher queries, transaction safety,
batch UNWIND operations, retries, and timeout handling.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from config.retrieval_config import (
    NEO4J_DATABASE,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USER,
)
from memory.graph.graph_repository import BaseGraphRepository

logger = logging.getLogger("neo4j_repository")

# Optional neo4j driver import
try:
    from neo4j import GraphDatabase, Driver
    from neo4j.exceptions import Neo4jError, ServiceUnavailable, DriverError
    HAS_NEO4J = True
except ImportError:
    GraphDatabase = None
    Driver = None
    Neo4jError = Exception
    ServiceUnavailable = Exception
    DriverError = Exception
    HAS_NEO4J = False


class Neo4jGraphRepository(BaseGraphRepository):
    """Production-grade Neo4j graph repository."""

    def __init__(
        self,
        uri: str = NEO4J_URI,
        user: str = NEO4J_USER,
        password: str = NEO4J_PASSWORD,
        database: str = NEO4J_DATABASE,
        max_retries: int = 3,
        retry_delay: float = 0.5,
    ):
        self._uri = uri
        self._user = user
        self._password = password
        self._database = database
        self._max_retries = max_retries
        self._retry_delay = retry_delay
        self._driver: Optional[Any] = None

        if HAS_NEO4J and self._uri and self._user and self._password:
            try:
                self._driver = GraphDatabase.driver(
                    self._uri,
                    auth=(self._user, self._password),
                    max_connection_lifetime=3600,
                    max_connection_pool_size=50,
                    connection_acquisition_timeout=10.0,
                )
            except Exception as exc:
                logger.warning("[Neo4j Repo] Failed to initialize Neo4j driver: %s", exc)

    def _execute_query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
        read_only: bool = False,
    ) -> List[Dict[str, Any]]:
        """Executes parameterized Cypher query with retry and error handling."""
        if not self._driver:
            logger.warning("[Neo4j Repo] Driver not initialized.")
            return []

        parameters = parameters or {}
        last_exception = None

        for attempt in range(1, self._max_retries + 1):
            try:
                with self._driver.session(database=self._database) as session:
                    if read_only:
                        result = session.execute_read(
                            lambda tx: list(tx.run(query, parameters))
                        )
                    else:
                        result = session.execute_write(
                            lambda tx: list(tx.run(query, parameters))
                        )
                    return [
                        rec.data() if hasattr(rec, "data") else rec
                        for rec in result
                    ]
            except (ServiceUnavailable, DriverError, Neo4jError) as exc:
                last_exception = exc
                logger.warning(
                    "[Neo4j Repo] Query attempt %d/%d failed: %s",
                    attempt,
                    self._max_retries,
                    exc,
                )
                if attempt < self._max_retries:
                    time.sleep(self._retry_delay * attempt)
            except Exception as exc:
                logger.error("[Neo4j Repo] Unexpected error executing query: %s", exc)
                return []

        logger.error("[Neo4j Repo] All retry attempts failed. Error: %s", last_exception)
        return []

    def add_entity(
        self,
        entity_id: str,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        eid = entity_id.strip().lower()
        if not eid:
            return False
        props = properties or {}
        query = (
            "MERGE (e:Entity {id: $eid}) "
            "SET e.label = $label, e += $props "
            "RETURN e.id AS id"
        )
        params = {"eid": eid, "label": label.strip(), "props": props}
        res = self._execute_query(query, params)
        return len(res) > 0

    def add_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        src = source_id.strip().lower()
        tgt = target_id.strip().lower()
        rtype = relation_type.strip().lower()
        if not src or not tgt or not rtype:
            return False

        props = properties or {}
        query = (
            "MERGE (s:Entity {id: $src}) ON CREATE SET s.label = $src_label "
            "MERGE (t:Entity {id: $tgt}) ON CREATE SET t.label = $tgt_label "
            "MERGE (s)-[r:RELATION {type: $rtype}]->(t) "
            "SET r += $props "
            "RETURN r"
        )
        params = {
            "src": src,
            "src_label": source_id.strip(),
            "tgt": tgt,
            "tgt_label": target_id.strip(),
            "rtype": rtype,
            "props": props,
        }
        res = self._execute_query(query, params)
        return len(res) > 0

    def upsert_entity(
        self,
        entity_id: str,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        return self.add_entity(entity_id, label, properties)

    def upsert_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        return self.add_relationship(source_id, target_id, relation_type, properties)

    def entity_lookup(self, entity_id: str) -> Optional[Dict[str, Any]]:
        eid = entity_id.strip().lower()
        if not eid:
            return None
        query = (
            "MATCH (e:Entity {id: $eid}) "
            "RETURN e.id AS id, e.label AS label, properties(e) AS props"
        )
        res = self._execute_query(query, {"eid": eid}, read_only=True)
        if res:
            rec = res[0]
            props = rec.get("props") or {}
            props["label"] = rec.get("label", eid)
            return props
        return None

    def multi_hop_query(self, start_entity: str, max_hops: int = 2) -> list[str]:
        start = start_entity.strip().lower()
        if not start:
            return []
        hops = max(1, int(max_hops))
        query = (
            f"MATCH (start:Entity {{id: $start}})-[*1..{hops}]-(reachable:Entity) "
            "WHERE reachable.id <> $start "
            "RETURN DISTINCT reachable.label AS label"
        )
        res = self._execute_query(query, {"start": start}, read_only=True)
        return sorted([r["label"] for r in res if r.get("label")])

    def neighborhood_query(self, start_entity: str, radius: int = 1) -> dict[str, Any]:
        start = start_entity.strip().lower()
        if not start:
            return {"nodes": [], "edges": []}
        r = max(1, int(radius))
        query = (
            f"MATCH (start:Entity {{id: $start}})-[rel*1..{r}]-(nbr:Entity) "
            "WITH collect(DISTINCT start) + collect(DISTINCT nbr) AS all_nodes "
            "UNWIND all_nodes AS n "
            "WITH DISTINCT n "
            "MATCH (n)-[r:RELATION]-(m:Entity) WHERE m IN all_nodes "
            "RETURN n.label AS source, m.label AS target, r.type AS relation"
        )
        res = self._execute_query(query, {"start": start}, read_only=True)
        nodes = set()
        edges = []
        for row in res:
            if row.get("source"):
                nodes.add(row["source"])
            if row.get("target"):
                nodes.add(row["target"])
            if row.get("source") and row.get("target"):
                edges.append({
                    "source": row["source"],
                    "target": row["target"],
                    "relation": row.get("relation", "near"),
                })
        return {"nodes": sorted(list(nodes)), "edges": edges}

    def shortest_path(self, start_entity: str, end_entity: str) -> list[str]:
        src = start_entity.strip().lower()
        tgt = end_entity.strip().lower()
        if not src or not tgt:
            return []
        query = (
            "MATCH path = shortestPath((s:Entity {id: $src})-[*]-(t:Entity {id: $tgt})) "
            "RETURN [n IN nodes(path) | n.label] AS labels"
        )
        res = self._execute_query(query, {"src": src, "tgt": tgt}, read_only=True)
        if res and res[0].get("labels"):
            return res[0]["labels"]
        return []

    def relationship_query(self, source_id: str, relation_type: str) -> list[str]:
        src = source_id.strip().lower()
        rtype = relation_type.strip().lower()
        if not src or not rtype:
            return []
        query = (
            "MATCH (s:Entity {id: $src})-[r:RELATION]-(t:Entity) "
            "WHERE r.type = $rtype "
            "RETURN DISTINCT t.label AS label"
        )
        res = self._execute_query(query, {"src": src, "rtype": rtype}, read_only=True)
        return sorted([r["label"] for r in res if r.get("label")])

    def delete_entity(self, entity_id: str) -> bool:
        eid = entity_id.strip().lower()
        if not eid:
            return False
        query = "MATCH (e:Entity {id: $eid}) DETACH DELETE e RETURN count(e) AS deleted"
        res = self._execute_query(query, {"eid": eid})
        return len(res) > 0 and res[0].get("deleted", 0) > 0

    def delete_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
    ) -> bool:
        src = source_id.strip().lower()
        tgt = target_id.strip().lower()
        rtype = relation_type.strip().lower()
        if not src or not tgt or not rtype:
            return False
        query = (
            "MATCH (s:Entity {id: $src})-[r:RELATION {type: $rtype}]-(t:Entity {id: $tgt}) "
            "DELETE r "
            "RETURN count(r) AS deleted"
        )
        res = self._execute_query(query, {"src": src, "tgt": tgt, "rtype": rtype})
        return len(res) > 0 and res[0].get("deleted", 0) > 0

    def batch_ingest(
        self,
        entities: list[dict[str, Any]],
        relationships: list[dict[str, Any]],
    ) -> bool:
        formatted_entities = []
        for ent in entities:
            eid = str(ent.get("entity_id") or ent.get("name") or "").strip().lower()
            lbl = str(ent.get("label") or ent.get("name") or "")
            if eid:
                formatted_entities.append({
                    "id": eid,
                    "label": lbl,
                    "props": ent.get("properties") or {},
                })

        formatted_rels = []
        for rel in relationships:
            src = str(rel.get("source") or "").strip().lower()
            tgt = str(rel.get("target") or "").strip().lower()
            rtype = str(rel.get("relation") or "near").strip().lower()
            if src and tgt:
                formatted_rels.append({
                    "src": src,
                    "src_label": str(rel.get("source")),
                    "tgt": tgt,
                    "tgt_label": str(rel.get("target")),
                    "rtype": rtype,
                })

        query = (
            "UNWIND $entities AS ent "
            "MERGE (e:Entity {id: ent.id}) "
            "SET e.label = ent.label, e += ent.props "
            "WITH count(*) AS dummy "
            "UNWIND $relationships AS rel "
            "MERGE (s:Entity {id: rel.src}) ON CREATE SET s.label = rel.src_label "
            "MERGE (t:Entity {id: rel.tgt}) ON CREATE SET t.label = rel.tgt_label "
            "MERGE (s)-[r:RELATION {type: rel.rtype}]->(t) "
            "RETURN count(*) AS ingested"
        )

        res = self._execute_query(
            query,
            {"entities": formatted_entities, "relationships": formatted_rels},
        )
        return len(res) > 0

    def health_check(self) -> bool:
        if not self._driver:
            return False
        try:
            with self._driver.session(database=self._database) as session:
                res = session.run("RETURN 1 AS status")
                record = res.single()
                return record is not None and record["status"] == 1
        except Exception as exc:
            logger.warning("[Neo4j Repo] Health check failed: %s", exc)
            return False

    def close(self) -> None:
        if self._driver:
            try:
                self._driver.close()
            except Exception:
                pass
            self._driver = None
