import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SearchBar } from "./SearchBar";

describe("SearchBar", () => {
  it("filters map points in Arabic/English and calls onSelectLocation when clicked", () => {
    const onSelect = vi.fn();
    render(<SearchBar onSelectLocation={onSelect} />);

    const input = screen.getByLabelText(/search locations or entities/i);
    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "المعادي" } });

    const option = screen.getByText("المعادي");
    fireEvent.click(option);

    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect.mock.calls[0]?.[0]?.label).toBe("المعادي");
  });
});
