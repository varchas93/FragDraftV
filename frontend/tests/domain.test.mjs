import test from "node:test";
import assert from "node:assert/strict";

function lane(status) { if (status === "open") return "live"; if (["completed", "closed", "locked"].includes(status)) return "completed"; return "upcoming"; }
function score(row, event) { return Number(row.elims || 0) * 10 + (event.include_contribution_points === false ? 0 : Math.floor(Number(String(row.contribution || 0).replace("%", "")) * .1)) + (event.include_assist_points ? Number(row.assists || 0) * .5 : 0); }
test("tournament lanes remain stable", () => { assert.equal(lane("open"), "live"); assert.equal(lane("completed"), "completed"); assert.equal(lane("upcoming"), "upcoming"); });
test("assist scoring is opt-in", () => { const row = { elims: 2, assists: 4, contribution: "20%" }; assert.equal(score(row, { include_assist_points: false, include_contribution_points: true }), 22); assert.equal(score(row, { include_assist_points: true, include_contribution_points: true }), 24); });
test("contribution scoring can be disabled", () => { const row = { elims: 3, contribution: "40%", assists: 0 }; assert.equal(score(row, { include_assist_points: false, include_contribution_points: false }), 30); });
