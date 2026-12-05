import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { SlideContent } from "../src/api/types";
import { formatSeconds } from "../src/components/common";
import { SlideView } from "../src/slides/Slide";

describe("SlideView", () => {
  it("renders contrast excerpts with anonymous labels", () => {
    const content: SlideContent = {
      type: "contrast",
      title: "Two approaches",
      prompt: "Which survives a slippery floor?",
      excerpts: [
        { label: "Response A", text: "Equal commands go straight." },
        { label: "Response B", text: "Measure and correct.", revised: true },
      ],
    };
    render(<SlideView content={content} />);
    expect(screen.getByRole("heading", { name: "Two approaches" })).toBeInTheDocument();
    expect(screen.getByText("Equal commands go straight.")).toBeInTheDocument();
    expect(screen.getByText("Response B · revised")).toBeInTheDocument();
  });

  it("escapes student text instead of rendering markup", () => {
    const content: SlideContent = {
      type: "quote",
      title: "Q",
      excerpts: [{ label: "Response A", text: "<img src=x onerror=alert(1)>" }],
    };
    const { container } = render(<SlideView content={content} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  });

  it("presents misconceptions as claims, not facts", () => {
    render(
      <SlideView
        content={{ type: "misconception", title: "Test it", statement: "Equal commands always go straight.", prompt: "Always?" }}
      />,
    );
    expect(screen.getByText("Claim:")).toBeInTheDocument();
    expect(screen.getByText("A claim to test")).toBeInTheDocument();
  });
});

describe("formatSeconds", () => {
  it("formats and clamps", () => {
    expect(formatSeconds(125)).toBe("2:05");
    expect(formatSeconds(0.2)).toBe("0:01");
    expect(formatSeconds(-3)).toBe("0:00");
  });
});
