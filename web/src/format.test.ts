import { expect, it } from "vitest";
import { fullTime, length, percent, plural, rupees, shortTime } from "./format";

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

it("writes times in India time, wherever the computer is", () => {
  expect(shortTime("2027-01-11T20:00:00Z")).toBe("Jan 12, 1:30 AM");
  expect(fullTime("2027-01-11T20:00:00Z")).toBe(
    "Tuesday, January 12, 2027 at 1:30 AM India time",
  );
});

it("writes how long a call was", () => {
  expect(length("2027-01-11T10:00:00Z", "2027-01-11T10:07:05Z")).toBe("7:05");
});
