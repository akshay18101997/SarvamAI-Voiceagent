import { expect, it } from "vitest";
import {
  fullTime,
  inFigures,
  length,
  percent,
  plural,
  rupees,
  shortTime,
} from "./format";

it.each([
  [0, "₹0"],
  [750, "₹750"],
  [9999, "₹9,999"],
  [125000, "₹1,25,000"],
  [1250000, "₹12,50,000"],
  [29.9, "₹29.90"],
])("writes %d the Indian way", (amount, written) => {
  expect(rupees(amount)).toBe(written);
});

it("writes rates and counts", () => {
  expect(percent(3.75)).toBe("3.75%");
  expect(plural(1, "mile")).toBe("1 mile");
  expect(plural(1.5, "mile")).toBe("1.5 miles");
});

it.each([
  [
    "2 lakh miles after spending 1 lakh 25 thousand rupees in the first 90 days.",
    "2,00,000 miles after spending ₹1,25,000 in the first 90 days.",
  ],
  [
    "750 rupees cashback after spending 10,000 rupees in the first 30 days.",
    "₹750 cashback after spending ₹10,000 in the first 30 days.",
  ],
])("turns spoken amounts into figures: %s", (spoken, written) => {
  expect(inFigures(spoken)).toBe(written);
});

it("writes times in India time, wherever the computer is", () => {
  expect(shortTime("2027-01-11T20:00:00Z")).toBe("12 Jan, 1:30 AM");
  expect(fullTime("2027-01-11T20:00:00Z")).toBe(
    "Tuesday, 12 January 2027, 1:30 AM",
  );
});

it("writes how long a call was", () => {
  expect(length("2027-01-11T10:00:00Z", "2027-01-11T10:07:05Z")).toBe("7:05");
});
