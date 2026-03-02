import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LoginPage from "../pages/LoginPage";
import type { AuthType } from "../api/client";

describe("LoginPage", () => {
  it("renders the auth type toggle and login button", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByText(/api key/i)).toBeInTheDocument();
    expect(screen.getByText(/master key/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /login/i })).toBeInTheDocument();
  });

  it("calls onLogin with key and api_key type by default", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);
    const input = screen.getByPlaceholderText(/api key/i);
    await userEvent.type(input, "my-api-key");
    await userEvent.click(screen.getByRole("button", { name: /login/i }));
    expect(onLogin).toHaveBeenCalledWith("my-api-key", "api_key");
  });

  it("calls onLogin with master_key type when toggle is switched", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);
    await userEvent.click(screen.getByText(/master key/i));
    const input = screen.getByPlaceholderText(/master key/i);
    await userEvent.type(input, "my-master-key");
    await userEvent.click(screen.getByRole("button", { name: /login/i }));
    expect(onLogin).toHaveBeenCalledWith("my-master-key", "master_key");
  });

  it("disables button when input is empty", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByRole("button", { name: /login/i })).toBeDisabled();
  });
});
