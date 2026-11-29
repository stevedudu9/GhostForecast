import type { ReactNode } from "react";
import type { Fold } from "../../api/baseline";
import { dateUtc, timeUtc } from "./format";

export default function FoldPicker({ folds, foldIndex, setFoldIndex, children }: {
  folds: Pick<Fold, "issue_at" | "train_end_at" | "points">[];
  foldIndex: number;
  setFoldIndex: (index: number) => void;
  children: ReactNode;
}) {
  const fold = folds[foldIndex];
  const firstPoint = fold.points[0];
  const lastPoint = fold.points[fold.points.length - 1];

  return (
    <section className="panel fold-panel" aria-label="Forecast fold">
      <div className="fold-controls">
        <label htmlFor="fold-select">Fold (UTC)</label>
        <button type="button" className="button icon-button" aria-label="Previous fold" disabled={foldIndex === 0}
          onClick={() => setFoldIndex(foldIndex - 1)}>‹</button>
        <select id="fold-select" value={foldIndex} onChange={(event) => setFoldIndex(Number(event.target.value))}>
          {folds.map((item, index) => <option key={item.issue_at} value={index}>
            {dateUtc(item.issue_at)} · #{index + 1}
          </option>)}
        </select>
        <button type="button" className="button icon-button" aria-label="Next fold" disabled={foldIndex === folds.length - 1}
          onClick={() => setFoldIndex(foldIndex + 1)}>›</button>
      </div>
      <dl className="fold-facts">
        <div><dt>Issue</dt><dd>{timeUtc(fold.issue_at)} UTC</dd></div>
        <div><dt>Last input</dt><dd>{timeUtc(fold.train_end_at)} UTC</dd></div>
        <div className="scored-hours"><dt>Scored hours</dt><dd>{timeUtc(firstPoint.target_at)} – {timeUtc(lastPoint.target_at)} UTC</dd></div>
        {children}
      </dl>
      <p role="status" className="sr-only">Fold {foldIndex + 1} of {folds.length}, issue {timeUtc(fold.issue_at)} UTC.</p>
    </section>
  );
}
