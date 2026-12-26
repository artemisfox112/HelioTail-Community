import { test,expect } from "vitest";
import {renderToStaticMarkup} from "react-dom/server";
import {remaining} from "./remaining";
import Budget from "./Budget.tsx";
test("never negative",()=>expect(remaining(50,90)).toBe(0));
test("subtract",()=>expect(remaining(75,28)).toBe(47));
test("shows balance",()=>expect(renderToStaticMarkup(<Budget/>)).toContain("100"));
