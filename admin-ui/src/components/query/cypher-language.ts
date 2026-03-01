import type { Completion } from "@codemirror/autocomplete";
import type { GraphSchema } from "../../api/types";

const CYPHER_KEYWORDS = [
  "MATCH", "WHERE", "RETURN", "WITH", "ORDER", "BY", "LIMIT", "SKIP",
  "OPTIONAL", "UNWIND", "AS", "AND", "OR", "NOT", "IN", "IS", "NULL",
  "TRUE", "FALSE", "DISTINCT", "CASE", "WHEN", "THEN", "ELSE", "END",
  "COUNT", "SUM", "AVG", "MIN", "MAX", "COLLECT", "EXISTS",
  "id", "labels", "type", "keys", "properties", "nodes", "relationships",
  "startNode", "endNode", "length", "size", "toString", "toInteger", "toFloat",
];

export function buildCompletions(schema: GraphSchema): Completion[] {
  const completions: Completion[] = [];

  for (const kw of CYPHER_KEYWORDS) {
    completions.push({ label: kw, type: "keyword" });
  }

  for (const cls of schema.entity_classes) {
    completions.push({ label: `:${cls}`, type: "type", detail: "entity class" });
  }

  for (const rel of schema.relation_types) {
    completions.push({ label: `:${rel}`, type: "type", detail: "relation type" });
  }

  for (const [cls, props] of Object.entries(schema.properties)) {
    for (const prop of props) {
      completions.push({ label: prop, type: "property", detail: cls });
    }
  }

  return completions;
}
