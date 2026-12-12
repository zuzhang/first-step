import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import { makeTask, mocked, renderApp } from "../testUtils";

describe("profile page", () => {
  it("loads, saves and shows Saved", async () => {
    mocked.getProfile.mockResolvedValue({ about_me: "Made-up note", updated_at: "x" });
    mocked.saveProfile.mockResolvedValue({ about_me: "Updated made-up note", updated_at: "y" });
    renderApp("/profile");
    const box = await screen.findByLabelText("About me");
    await screen.findByDisplayValue("Made-up note");
    expect(screen.getByText("12 / 4000")).toBeInTheDocument();
    await userEvent.clear(box);
    await userEvent.type(box, "Updated made-up note");
    expect(screen.queryByText("Saved")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(mocked.saveProfile).toHaveBeenCalledWith("Updated made-up note");
    expect(await screen.findByText("Saved")).toBeInTheDocument();
    expect(
      screen.getByText(/Shared with every task's chat\. Add things like your English level/),
    ).toBeInTheDocument();
  });

  it("blocks saving over 4000 characters", async () => {
    mocked.getProfile.mockResolvedValue({ about_me: "", updated_at: "x" });
    renderApp("/profile");
    const box = await screen.findByLabelText("About me");
    await screen.findByText("0 / 4000");
    fireEvent.change(box, { target: { value: "x".repeat(4001) } });
    expect(screen.getByText(/4001 \/ 4000/)).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    await userEvent.click(save);
    expect(mocked.saveProfile).not.toHaveBeenCalled();
  });

  it("shows an error when saving fails and stays usable", async () => {
    mocked.getProfile.mockResolvedValue({ about_me: "", updated_at: "x" });
    mocked.saveProfile.mockRejectedValue(new ApiError(0, "Can't reach the backend. Is it running?"));
    renderApp("/profile");
    await screen.findByText("0 / 4000");
    await userEvent.type(screen.getByLabelText("About me"), "hi");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the backend");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("is reached from the About me link on the task list", async () => {
    mocked.listTasks.mockResolvedValue([makeTask(1, "Water the sample plant")]);
    mocked.getProfile.mockResolvedValue({ about_me: "", updated_at: "x" });
    renderApp();
    await userEvent.click(await screen.findByRole("link", { name: "About me" }));
    expect(await screen.findByRole("heading", { name: "About me" })).toBeInTheDocument();
  });
});
