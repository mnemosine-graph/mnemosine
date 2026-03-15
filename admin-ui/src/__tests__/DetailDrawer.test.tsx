import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import DetailDrawer from "../components/graph/DetailDrawer";

describe("DetailDrawer (fixed panel)", () => {
  it("renders as a fixed panel with data-testid", () => {
    const data = { id: "1", label: "Person", entityClass: "Person", properties: { age: 30 } };
    const { container } = render(<DetailDrawer data={data} />);
    expect(container.querySelector("[data-testid='detail-panel']")).toBeInTheDocument();
  });

  it("shows node title and entity class", () => {
    const data = { id: "1", label: "Alice", entityClass: "Person", properties: {} };
    render(<DetailDrawer data={data} />);
    expect(screen.getByText("Alice")).toBeInTheDocument();
    expect(screen.getByText("Person")).toBeInTheDocument();
  });

  it("shows properties when present", () => {
    const data = { id: "1", label: "Alice", entityClass: "Person", properties: { age: 30, city: "Rome" } };
    render(<DetailDrawer data={data} />);
    expect(screen.getByText("age")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
    expect(screen.getByText("city")).toBeInTheDocument();
    expect(screen.getByText("Rome")).toBeInTheDocument();
  });

  it("shows edge info when data is an edge", () => {
    const data = { id: "e1", label: "KNOWS", source: "1", target: "2", properties: {} };
    render(<DetailDrawer data={data} />);
    expect(screen.getByText("KNOWS")).toBeInTheDocument();
    expect(screen.getByText("Relationship")).toBeInTheDocument();
  });

  it("shows empty state when data is null", () => {
    const { container } = render(<DetailDrawer data={null} />);
    expect(container.querySelector("[data-testid='detail-panel']")).toBeInTheDocument();
    expect(screen.getByText(/hover over a node/i)).toBeInTheDocument();
  });
});
