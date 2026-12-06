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

describe("knowledge reveal slide", () => {
  it("renders bands, concept text status and coverage without colour-only meaning", () => {
    render(
      <SlideView
        content={{
          type: "knowledge_reveal",
          title: "What we know: Motion",
          question: "How does it know?",
          total: 7,
          bands: [
            { label: "Fresh explorer – Competent builder", count: 4 },
            { label: "Seasoned problem-solver – Resident wizard", count: 3 },
          ],
          concepts: [
            { label: "Measuring actual robot motion", status: "demonstrated" },
            { label: "External disturbances", status: "mixed" },
          ],
          coverage: { demonstrated: 1, total: 2 },
          prompt: "Which of these ideas could someone here explain?",
          note: "Anonymous and provisional",
        }}
      />,
    );
    expect(screen.getByText("Fresh explorer – Competent builder")).toBeInTheDocument();
    expect(screen.getByText("Mixed: let's test it")).toBeInTheDocument();
    expect(screen.getByText(/1 of 2 key ideas/)).toBeInTheDocument();
  });

  it("small-group reveal shows no breakdown", () => {
    const { container } = render(
      <SlideView
        content={{
          type: "knowledge_reveal",
          title: "What we know",
          question: "Q",
          total: 3,
          bands: [],
          concepts: [],
          prompt: "Let's hear a few ideas aloud.",
        }}
      />,
    );
    expect(container.querySelector("ul")).toBeNull();
    expect(container.textContent).toContain("Let's hear a few ideas aloud.");
  });
});

describe("show call slide", () => {
  it("renders one anonymous excerpt with a question, no verdict", () => {
    const { container } = render(
      <SlideView
        content={{
          type: "show_call",
          title: "Let's build on this one",
          excerpt: { label: "Response C", text: "Measure the wheels and compare." },
          prompt: "What is this answer doing well? What would you add or test?",
          follow_up: "Which part would you check first?",
          note: "Shared anonymously to think with, not to judge",
        }}
      />,
    );
    expect(container.textContent).toContain("Response C");
    expect(container.textContent).toContain("Let's look at one together");
    expect(container.textContent).toContain("Which part would you check first?");
  });
});
