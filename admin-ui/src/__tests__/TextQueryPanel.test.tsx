import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import TextQueryPanel from "../components/query/TextQueryPanel";

describe("TextQueryPanel", () => {
  it("renders query input and strategy selector", () => {
    render(<TextQueryPanel onSubmit={vi.fn()} loading={false} />);
    expect(screen.getByPlaceholderText(/query/i)).toBeInTheDocument();
    expect(screen.getByText(/run query/i)).toBeInTheDocument();
  });

  it("calls onSubmit with query and options", async () => {
    const onSubmit = vi.fn();
    render(<TextQueryPanel onSubmit={onSubmit} loading={false} />);
    await userEvent.type(screen.getByPlaceholderText(/query/i), "Who is Einstein?");
    await userEvent.click(screen.getByText(/run query/i));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        query: "Who is Einstein?",
        strategy: "hybrid",
      }),
    );
  });

  it("disables button when loading", () => {
    render(<TextQueryPanel onSubmit={vi.fn()} loading={true} />);
    expect(screen.getByRole("button", { name: /running/i })).toBeDisabled();
  });
});
