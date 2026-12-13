import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import userEvent from "@testing-library/user-event";
import { emptyPlan, makeTask, mocked, renderApp } from "./testUtils";

describe("App", () => {
  it("renders the title and ok health", async () => {
    mocked.listTasks.mockResolvedValue([]);
    renderApp("/tasks");
    expect(screen.getByRole("heading", { name: "First Step" })).toBeInTheDocument();
    expect(await screen.findByText("Backend")).toBeInTheDocument();
    expect(screen.getByText("ok")).toBeInTheDocument();
  });

  it("shows Backend: unavailable when health fails", async () => {
    mocked.listTasks.mockResolvedValue([]);
    renderApp("/tasks", false);
    expect(await screen.findByText("Backend")).toBeInTheDocument();
    expect(screen.getByText("unavailable")).toBeInTheDocument();
  });

  it("shows Today's Plan at / and All Tasks at /tasks", async () => {
    mocked.getTodayPlan.mockResolvedValue(emptyPlan);
    mocked.getPlanningSettings.mockResolvedValue({ utilization_percent: 70 });
    mocked.listTasks.mockResolvedValue([makeTask(1, "Water the sample plant")]);
    renderApp("/");
    expect(await screen.findByText("Set up your time slots first")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Today's Plan" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "All Tasks" }));
    expect(await screen.findByText("Water the sample plant")).toBeInTheDocument();
  });

  it("redirects unknown routes to Today's Plan", async () => {
    mocked.getTodayPlan.mockResolvedValue(emptyPlan);
    mocked.getPlanningSettings.mockResolvedValue({ utilization_percent: 70 });
    renderApp("/nowhere/at/all");
    expect(await screen.findByText("Set up your time slots first")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Today's Plan" })).toBeInTheDocument();
  });
});
