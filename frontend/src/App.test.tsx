import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { makeTask, mocked, renderApp } from "./testUtils";

describe("App", () => {
  it("renders the title and ok health", async () => {
    mocked.listTasks.mockResolvedValue([]);
    renderApp();
    expect(screen.getByRole("heading", { name: "First Step" })).toBeInTheDocument();
    expect(await screen.findByText("Backend: ok")).toBeInTheDocument();
  });

  it("shows Backend: unavailable when health fails", async () => {
    mocked.listTasks.mockResolvedValue([]);
    renderApp("/", false);
    expect(await screen.findByText("Backend: unavailable")).toBeInTheDocument();
  });

  it("redirects unknown routes to the list", async () => {
    mocked.listTasks.mockResolvedValue([makeTask(1, "Water the sample plant")]);
    renderApp("/nowhere/at/all");
    expect(await screen.findByText("Water the sample plant")).toBeInTheDocument();
  });
});
