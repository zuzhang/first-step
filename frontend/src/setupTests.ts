import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Every component goes through ./api, so tests replace it and never hit the network.
vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return {
    ...actual,
    getHealth: vi.fn(),
    listTasks: vi.fn(),
    getTask: vi.fn(),
    createTask: vi.fn(),
    updateTask: vi.fn(),
    deleteTask: vi.fn(),
    addStep: vi.fn(),
    updateStep: vi.fn(),
    completeStep: vi.fn(),
    deleteStep: vi.fn(),
    getProfile: vi.fn(),
    saveProfile: vi.fn(),
    listMessages: vi.fn(),
    sendMessage: vi.fn(),
    getFirstStep: vi.fn(),
    makeSmaller: vi.fn(),
    getPrepPack: vi.fn(),
    generatePrepPack: vi.fn(),
    listSlots: vi.fn(),
    createSlot: vi.fn(),
    updateSlot: vi.fn(),
    deleteSlot: vi.fn(),
    addExampleSlots: vi.fn(),
    getTodayPlan: vi.fn(),
    replanToday: vi.fn(),
    completePlanItem: vi.fn(),
    movePlanItem: vi.fn(),
    getPlanningSettings: vi.fn(),
    savePlanningSettings: vi.fn(),
  };
});

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});
