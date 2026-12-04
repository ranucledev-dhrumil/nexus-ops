import React from "react";

interface RedactedTextProps {
  text: string;
}

const REDACTED_PATTERN = /(\[REDACTED:[^\]]+\])/g;

export const RedactedText: React.FC<RedactedTextProps> = ({ text }) => {
  const parts = text.split(REDACTED_PATTERN);
  return (
    <>
      {parts.map((part, idx) =>
        part.startsWith("[REDACTED:") && part.endsWith("]") ? (
          <span
            key={idx}
            className="inline-flex items-center px-1.5 py-0.5 mx-0.5 rounded-xs bg-primary-container text-on-primary-container border border-outline-variant font-mono text-mono-sm"
          >
            {part}
          </span>
        ) : (
          <React.Fragment key={idx}>{part}</React.Fragment>
        )
      )}
    </>
  );
};
