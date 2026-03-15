import { describe, it, expect, vi } from "vitest";
import { render } from "@testing-library/react";
import CypherEditor from "../components/query/CypherEditor";

describe("CypherEditor", () => {
  it("renders with line wrapping enabled (cm-lineWrapping class present)", () => {
    const { container } = render(
      <CypherEditor schema={null} onSubmit={vi.fn()} loading={false} />,
    );
    const cmContent = container.querySelector(".cm-lineWrapping");
    expect(cmContent).toBeInTheDocument();
  });

  it("renders an editor that accepts input", () => {
    const { container } = render(
      <CypherEditor schema={null} onSubmit={vi.fn()} loading={false} />,
    );
    const cmEditor = container.querySelector(".cm-editor");
    expect(cmEditor).toBeInTheDocument();
  });
});
