# Stage Checklists

## Phase 0 Checklist

1. Register contest name, problem identifier, submission language, question count, deadline, page limit, official template rule, AI-use rule, and extra deliverables.
2. Copy official problem statements, data files, images, and user-provided templates into `01-shared/`.
3. Confirm whether the bundled template or user template will be used.
4. Run an empty-project LaTeX compile check before writing contest content into the template.
5. Define the global paper skeleton and page budget.
6. Stop if any official rule, required input, template, or compile dependency is missing.
7. Stop and report to the user.

## Phase 1 Checklist

1. Parse the contest background, objects, goals, constraints, and hidden ambiguities.
2. List all missing facts that must be confirmed.
3. List all external data that may need to be searched or collected.
4. Build a literature package with links, BibTeX, abstract, and contest-specific relevance.
5. Draft the initial modeling idea document.
6. Run at least one captain review round.
7. Get captain approval for the global paper skeleton and page budget.
8. Let the writer draft non-solution sections only.
9. Stop and report to the user.

## Phase 2 Checklist Per Sub-question

1. Finish the modeling document.
2. List preprocessing needs if data is involved.
3. List all required figures and define one academic visual style.
4. Run captain review on the modeling document.
5. Finish code and outputs.
6. Run captain review on code and results.
7. Draft the LaTeX content inside the approved global paper skeleton.
8. Run captain review on the writing.
9. Stop and report to the user.

## Phase 3 Checklist

1. Let the writer define the sensitivity-analysis demand.
2. Let the coder produce the required runs and figures.
3. Write the sensitivity-analysis section.
4. Write strengths, weaknesses, and future work.
5. Write the abstract last.
6. Stop and report to the user.

## Phase 4 Checklist

1. Compile the final PDF.
2. Count pages using the contest's stated rule before making late edits.
3. Review LaTeX logs for errors, undefined references, missing citations, overfull boxes that affect output, missing figures, and bibliography failures.
4. Check PDF layout, figure placement, caption quality, table overflow, page numbering, and typo-level issues.
5. Cross-check suspicious PDF issues in the LaTeX source.
6. Confirm AI-use report handling according to the contest rule.
7. Deliver the final paper and workspace guide.
8. Stop.

## Blocker Rule

If any mandatory package, template, network source, data source, compilation dependency, or permission is missing, stop and ask the user. Do not substitute another method unless the user explicitly approves it.
