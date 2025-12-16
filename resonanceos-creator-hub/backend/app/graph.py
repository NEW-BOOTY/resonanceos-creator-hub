from __future__ import annotations
from neo4j import GraphDatabase

class Graph:
    def __init__(self, uri: str, user: str, password: str):
        self._driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self) -> None:
        self._driver.close()

    def upsert_user(self, user_id: int, email: str, display_name: str) -> None:
        q = """
        MERGE (u:User {id: $id})
        SET u.email=$email, u.display_name=$display_name
        """
        with self._driver.session() as s:
            s.run(q, id=user_id, email=email, display_name=display_name)

    def upsert_asset(self, asset_id: int, title: str, provenance_hash: str, provenance_mark: str) -> None:
        q = """
        MERGE (a:Asset {id: $id})
        SET a.title=$title, a.provenance_hash=$ph, a.provenance_mark=$pm
        """
        with self._driver.session() as s:
            s.run(q, id=asset_id, title=title, ph=provenance_hash, pm=provenance_mark)

    def link_created(self, user_id: int, asset_id: int) -> None:
        q = """
        MATCH (u:User {id:$uid}), (a:Asset {id:$aid})
        MERGE (u)-[:CREATED]->(a)
        """
        with self._driver.session() as s:
            s.run(q, uid=user_id, aid=asset_id)

    def link_purchase(self, buyer_id: int, asset_id: int, order_id: int) -> None:
        q = """
        MATCH (u:User {id:$uid}), (a:Asset {id:$aid})
        MERGE (o:Order {id:$oid})
        MERGE (u)-[:PURCHASED]->(o)
        MERGE (o)-[:FOR_ASSET]->(a)
        """
        with self._driver.session() as s:
            s.run(q, uid=buyer_id, aid=asset_id, oid=order_id)

    def link_license(self, user_id: int, asset_id: int, scope: str) -> None:
        q = """
        MATCH (u:User {id:$uid}), (a:Asset {id:$aid})
        MERGE (u)-[l:LICENSED {scope:$scope}]->(a)
        """
        with self._driver.session() as s:
            s.run(q, uid=user_id, aid=asset_id, scope=scope)

    def provenance_subgraph(self, asset_id: int) -> list[dict]:
        q = """
        MATCH p=(n)-[*..3]-(a:Asset {id:$aid})
        RETURN p LIMIT 50
        """
        with self._driver.session() as s:
            res = s.run(q, aid=asset_id)
            out = []
            for r in res:
                out.append({"path": str(r["p"])})
            return out
