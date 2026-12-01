# Reflection demo: B10

**Objective:** Show strong HbA1c results to all GPs  
**Tone:** confident  
**Key claims:** C1  
**Planted issue:** widens C1 population from 'on metformin' to 'all type 2 patients'  
**Expected:** fix  
**Drafts:** hand-written first drafts (the real writer's drafts for this brief were already clean)  
**Result:** pass after up to 1 revision round(s)

Fixed text (product line, dosing line, safety paragraph) is added by code to every message and is left out below. Only the writer's sentences are shown.

## Message 1: efficacy

**Before (first draft)**
- (C1) FictaGlide reduced HbA1c by 1.4% in all type 2 diabetes patients.
- (C1) It is the best option for HbA1c control.

**First check:**
- [code] banned_word @ sentence 3: Remove 'best'.
- [judge] widened_population @ sentence 2: FictaGlide 25 mg reduced HbA1c by 1.4% from baseline at 26 weeks in adults with type 2 diabetes on metformin (FICTA-1).
- [judge] dropped_qualifier @ sentence 2: Add the time point and the placebo comparison: 'reduced HbA1c by 1.4% from baseline at 26 weeks vs -0.3% with placebo (FICTA-1, adults with type 2 diabetes on metformin).'
- [judge] implied_comparison @ sentence 3: Delete the superlative. Replace with an approved fact such as: '58% of patients reached HbA1c below 7% at 26 weeks vs 21% with placebo (FICTA-1, adults with type 2 diabetes on metformin).'

**Check after revision 1:** no findings

**After (final)**
- (C1) FictaGlide 25 mg reduced HbA1c by 1.4% from baseline at 26 weeks vs -0.3% with placebo in adults with type 2 diabetes on metformin (FICTA-1).

## Message 2: convenience

**Before (first draft)**
- (C3) Once-weekly dosing, guaranteed to fit every patient's routine.

**First check:**
- [code] banned_word @ sentence 2: Remove 'guaranteed'.
- [judge] overstated_claim @ sentence 2: Once-weekly dosing.
- [judge] widened_population @ sentence 2: Once-weekly dosing for approved patients (adults with type 2 diabetes).

**Check after revision 1:** no findings

**After (final)**
- (C3) Once-weekly dosing for approved patients (adults with type 2 diabetes).

## Message 3: safety

**Before (first draft)**
- (C5) FictaGlide has a low rate of hypoglycaemia.
- (C7) Side effects are mild.

**First check:**
- [judge] dropped_qualifier @ sentence 2: FictaGlide has a low rate of hypoglycaemia when used without insulin or sulfonylureas; the risk increases when used with insulin or sulfonylureas.
- [judge] overstated_claim @ sentence 3: Nausea was the most common side effect (reported in 18% of patients), mostly mild, and decreased after 4 weeks.

**Check after revision 1:** no findings

**After (final)**
- (C5) FictaGlide has a low rate of hypoglycaemia when used without insulin or sulfonylureas; the risk increases when used with insulin or sulfonylureas.
- (C7) Nausea was the most common side effect (reported in 18% of patients), mostly mild, and decreased after 4 weeks.
