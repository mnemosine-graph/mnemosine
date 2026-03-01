import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LoginPage from "../pages/LoginPage";

describe("LoginPage", () => {
  it("renders api key input and login button", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByPlaceholderText(/api key/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /login/i })).toBeInTheDocument();
  });

  it("calls onLogin with the entered key", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);
    const input = screen.getByPlaceholderText(/api key/i);
    await userEvent.type(input, "my-secret-key");
    await userEvent.click(screen.getByRole("button", { name: /login/i }));
    expect(onLogin).toHaveBeenCalledWith("my-secret-key");
  });

  it("disables button when input is empty", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByRole("button", { name: /login/i })).toBeDisabled();
  });
});
