import { useEffect, useRef, useState } from "react";
import { Button, Space } from "antd";
import { ThunderboltOutlined } from "@ant-design/icons";
import { EditorView, keymap } from "@codemirror/view";
import { EditorState } from "@codemirror/state";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { autocompletion, type CompletionContext } from "@codemirror/autocomplete";
import { syntaxHighlighting, defaultHighlightStyle } from "@codemirror/language";
import type { GraphInfo } from "../../api/types";
import { buildCompletions } from "./cypher-language";

interface Props {
  schema: GraphInfo | null;
  onSubmit: (cypher: string) => void;
  loading: boolean;
}

export default function CypherEditor({ schema, onSubmit, loading }: Props) {
  const editorRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const [cypher, setCypher] = useState("");

  useEffect(() => {
    if (!editorRef.current) return;

    const completions = schema ? buildCompletions(schema) : [];

    const cypherCompletion = (context: CompletionContext) => {
      const word = context.matchBefore(/[\w:.]*/);
      if (!word) return null;
      return {
        from: word.from,
        options: completions,
        validFor: /^[\w:.]*$/,
      };
    };

    const view = new EditorView({
      parent: editorRef.current,
      state: EditorState.create({
        doc: cypher,
        extensions: [
          keymap.of([...defaultKeymap, ...historyKeymap]),
          history(),
          syntaxHighlighting(defaultHighlightStyle),
          autocompletion({ override: [cypherCompletion], activateOnTyping: true }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              setCypher(update.state.doc.toString());
            }
          }),
          EditorView.theme({
            "&": { fontSize: "13px", border: "1px solid #d9d9d9", borderRadius: "6px" },
            ".cm-content": { padding: "8px", minHeight: "80px", fontFamily: "monospace" },
            "&.cm-focused": { outline: "none", borderColor: "#1890ff" },
          }),
          EditorView.lineWrapping,
        ],
      }),
    });

    viewRef.current = view;
    return () => view.destroy();
    // Intentionally only run on schema change to avoid recreating editor on every keystroke
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [schema]);

  const handleSubmit = () => {
    const text = viewRef.current?.state.doc.toString() ?? cypher;
    if (text.trim()) onSubmit(text.trim());
  };

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="middle">
      <div ref={editorRef} />
      <Button
        type="primary"
        icon={<ThunderboltOutlined />}
        block
        onClick={handleSubmit}
        loading={loading}
        disabled={loading}
      >
        {loading ? "Running..." : "Run Cypher"}
      </Button>
    </Space>
  );
}
