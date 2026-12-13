/-
  Standing Ledger (vef-ledger/0.1): machine-checked rules.

  Lean 4 core only (no Mathlib). Every definition below is executable and is mirrored,
  line for line, by `src/viridis_eco_funding/ledger/engine.py`. The `#eval` vectors at
  the end are the same vectors the Python test suite checks, so the proved model and the
  shipped code are tied together by shared outputs.

  What is proved: the accounting rules of the ledger (ratchet, persistence vesting,
  gain ceiling, like-for-like cover, irreversibility, double entry).
  What is NOT proved: that any reading is true, that the intelligence bound holds for
  ecosystems (a conjecture), or any claim about economies.

  Units: natural numbers of micro complexity-hectares.
-/

namespace StandingLedger

/-! ## 1. One node: ratchet and persistence vesting -/

/-- State of one node.
  `h`   high-water mark: the highest effective reading ever seen;
  `w`   recognised level: the highest level held for `V` consecutive periods;
  `win` the most recent effective readings, newest first (at most `V + 1`);
  `x`   the latest effective reading. -/
structure Node where
  h : Nat
  w : Nat
  win : List Nat
  x : Nat
  deriving Repr, DecidableEq

/-- Minimum of a list (0 for the empty list, which never occurs in a window). -/
def listMin : List Nat → Nat
  | [] => 0
  | [a] => a
  | a :: b :: t => min a (listMin (b :: t))

/-- A node starts at its baseline: everything standing at baseline is recognised. -/
def init (b : Nat) : Node := { h := b, w := b, win := [b], x := b }

/-- Effective reading.
  * No reading this period: nothing above the recognised level counts as observed.
  * A reading above the gain ceiling is clipped to `h + cap`. -/
def effReading (n : Node) (cap : Option Nat) (r : Option Nat) : Nat :=
  match r with
  | none => min n.x n.w
  | some v =>
    match cap with
    | none => v
    | some c => min v (n.h + c)

/-- One period. `V` is the number of periods a level must persist before it is recognised. -/
def step (V : Nat) (cap : Option Nat) (n : Node) (r : Option Nat) : Node :=
  let x := effReading n cap r
  let win := (x :: n.win).take (V + 1)
  let w := if win.length = V + 1 then max n.w (listMin win) else n.w
  { h := max n.h x, w := w, win := win, x := x }

/-- A whole history of readings from a baseline. -/
def run (V : Nat) (cap : Option Nat) (b : Nat) (rs : List (Option Nat)) : Node :=
  rs.foldl (step V cap) (init b)

/-- Well-formed node: recognised level never above the high-water mark. -/
def Node.ok (n : Node) : Prop := n.w ≤ n.h

theorem listMin_le_head (a : Nat) (t : List Nat) : listMin (a :: t) ≤ a := by
  cases t with
  | nil => simp [listMin]
  | cons b t => simp [listMin]; exact Nat.min_le_left _ _

theorem listMin_le_of_mem : ∀ (l : List Nat) (y : Nat), y ∈ l → listMin l ≤ y := by
  intro l
  induction l with
  | nil => intro y hy; cases hy
  | cons a t ih =>
    intro y hy
    cases t with
    | nil =>
      simp at hy; subst hy; simp [listMin]
    | cons b t =>
      simp only [listMin]
      rcases List.mem_cons.mp hy with h | h
      · subst h; exact Nat.min_le_left _ _
      · exact Nat.le_trans (Nat.min_le_right _ _) (ih y h)

theorem take_head (V : Nat) (x : Nat) (l : List Nat) :
    (x :: l).take (V + 1) = x :: l.take V := by
  simp [List.take]

/-- The window minimum never exceeds the newest reading. -/
theorem winMin_le_x (V x : Nat) (l : List Nat) :
    listMin ((x :: l).take (V + 1)) ≤ x := by
  rw [take_head]; exact listMin_le_head _ _

/-- L1a. Ratchet: the recognised level never falls. -/
theorem step_w_mono (V : Nat) (cap : Option Nat) (n : Node) (r : Option Nat) :
    n.w ≤ (step V cap n r).w := by
  unfold step
  simp only
  split
  · exact Nat.le_max_left _ _
  · exact Nat.le_refl _

/-- L1b. Ratchet: the high-water mark never falls. -/
theorem step_h_mono (V : Nat) (cap : Option Nat) (n : Node) (r : Option Nat) :
    n.h ≤ (step V cap n r).h := by
  unfold step; exact Nat.le_max_left _ _

/-- L2. Backed recognition: a newly recognised level is never above what is standing now. -/
theorem step_backed (V : Nat) (cap : Option Nat) (n : Node) (r : Option Nat) :
    (step V cap n r).w ≤ max n.w (step V cap n r).x := by
  unfold step
  simp only
  split
  · have := winMin_le_x V (effReading n cap r) n.win
    omega
  · exact Nat.le_max_left _ _

/-- L1c. The recognised level stays at or below the high-water mark. -/
theorem step_ok (V : Nat) (cap : Option Nat) (n : Node) (r : Option Nat) (hn : n.ok) :
    (step V cap n r).ok := by
  have hb := step_backed V cap n r
  unfold Node.ok at *
  have hx : (step V cap n r).x ≤ (step V cap n r).h := by
    unfold step; exact Nat.le_max_right _ _
  have hh := step_h_mono V cap n r
  omega

/-- L3. No recognition without persistence: if the recognised level rose this period,
  the window is full (`V + 1` readings, spanning `V` periods) and every reading in it is
  at or above the new level. -/
theorem step_persistence (V : Nat) (cap : Option Nat) (n : Node) (r : Option Nat)
    (hrise : n.w < (step V cap n r).w) :
    (step V cap n r).win.length = V + 1 ∧
      ∀ y ∈ (step V cap n r).win, (step V cap n r).w ≤ y := by
  unfold step at *
  simp only at *
  split at hrise
  · rename_i hlen
    refine ⟨hlen, ?_⟩
    intro y hy
    simp only [hlen, ite_true]
    have hmin := listMin_le_of_mem _ y hy
    omega
  · omega

/-- L7. Gain ceiling: with a ceiling `c`, the high-water mark rises by at most `c` per period. -/
theorem step_ceiling (V c : Nat) (n : Node) (r : Option Nat) (hn : n.ok) :
    (step V (some c) n r).h ≤ n.h + c := by
  unfold Node.ok at hn
  unfold step effReading
  simp only
  cases r with
  | none => simp only; omega
  | some v => simp only; omega

/-- Invariants of a whole run. -/
theorem run_ok_aux (V : Nat) (cap : Option Nat) (rs : List (Option Nat)) :
    ∀ n : Node, n.ok → (rs.foldl (step V cap) n).ok ∧ n.w ≤ (rs.foldl (step V cap) n).w
      ∧ n.h ≤ (rs.foldl (step V cap) n).h := by
  induction rs with
  | nil => intro n hn; exact ⟨hn, Nat.le_refl _, Nat.le_refl _⟩
  | cons r rs ih =>
    intro n hn
    have h1 := step_ok V cap n r hn
    have ⟨a, b, c⟩ := ih (step V cap n r) h1
    have hw := step_w_mono V cap n r
    have hh := step_h_mono V cap n r
    exact ⟨a, Nat.le_trans hw b, Nat.le_trans hh c⟩

theorem init_ok (b : Nat) : (init b).ok := by simp [init, Node.ok]

/-- The recognised level of any history is at least the baseline (principal is kept on the
  books) and at most the high-water mark. -/
theorem run_bounds (V : Nat) (cap : Option Nat) (b : Nat) (rs : List (Option Nat)) :
    b ≤ (run V cap b rs).w ∧ (run V cap b rs).w ≤ (run V cap b rs).h := by
  have ⟨a, hw, _⟩ := run_ok_aux V cap rs (init b) (init_ok b)
  unfold run
  exact ⟨by simpa [init] using hw, a⟩

/-- Ceiling over a history: after `t` periods the high-water mark is at most `b + t * c`. -/
theorem run_ceiling (V c : Nat) (b : Nat) (rs : List (Option Nat)) :
    (run V (some c) b rs).h ≤ b + rs.length * c := by
  suffices h : ∀ n : Node, n.ok →
      (rs.foldl (step V (some c)) n).h ≤ n.h + rs.length * c by
    simpa [init, run] using h (init b) (init_ok b)
  induction rs with
  | nil => intro n _; simp
  | cons r rs ih =>
    intro n hn
    have h1 := step_ok V (some c) n r hn
    have h2 := step_ceiling V c n r hn
    have h3 := ih (step V (some c) n r) h1
    simp only [List.foldl, List.length_cons]
    have : (rs.length + 1) * c = rs.length * c + c := by
      rw [Nat.add_mul]; simp
    omega

/-- Degrade-then-restore earns nothing: if no reading ever exceeds the baseline, the
  recognised level is exactly the baseline, whatever the path. -/
theorem no_gain_below_baseline (V : Nat) (cap : Option Nat) (b : Nat)
    (rs : List (Option Nat)) (hrs : ∀ v, some v ∈ rs → v ≤ b) :
    (run V cap b rs).w = b ∧ (run V cap b rs).h = b := by
  suffices h : ∀ n : Node, n.w = b → n.h = b → n.x ≤ b →
      (rs.foldl (step V cap) n).w = b ∧ (rs.foldl (step V cap) n).h = b by
    exact h (init b) rfl rfl (Nat.le_refl _)
  induction rs with
  | nil => intro n hw hh _; exact ⟨hw, hh⟩
  | cons r rs ih =>
    intro n hw hh hx
    have hrs' : ∀ v, some v ∈ rs → v ≤ b := fun v hv => hrs v (List.mem_cons_of_mem _ hv)
    have hxe : effReading n cap r ≤ b := by
      unfold effReading
      cases r with
      | none => simp only; omega
      | some v =>
        have hv : v ≤ b := hrs v (List.mem_cons_self ..)
        cases cap with
        | none => simpa using hv
        | some c => simp only; omega
    have hmin := winMin_le_x V (effReading n cap r) n.win
    apply ih hrs' (step V cap n r)
    · unfold step; simp only; split <;> omega
    · unfold step; simp only; omega
    · unfold step; simp only; exact hxe

/-! ## 2. Accounts: gain, shortfall, cover -/

/-- A node with its ledger account.
  `base`  baseline level; `cls` condition class (higher is better); `basin` basin id;
  `kind`  0 ecological, any other code economic;
  `repl`  replacement time in periods; `cover` cover applied to this node;
  `out`   recognised gain this node has assigned to cover other nodes. -/
structure Acct where
  node : Node
  base : Nat
  cls : Nat
  basin : Nat
  kind : Nat
  repl : Nat
  cover : Nat
  out : Nat
  deriving Repr, DecidableEq

/-- Recognised gain above baseline. -/
def gain (a : Acct) : Nat := a.node.w - a.base
/-- Share of gain held back for connectivity (`r` basis points). -/
def reserve (r : Nat) (a : Acct) : Nat := gain a * r / 10000
/-- Gain still free to assign as cover. -/
def assignable (r : Nat) (a : Acct) : Nat := gain a - reserve r a - a.out
/-- Standing complexity below the recognised level. -/
def shortfall (a : Acct) : Nat := a.node.w - a.node.x
/-- Shortfall not yet covered. -/
def openOb (a : Acct) : Nat := shortfall a - a.cover

/-- When may `amt` units of `src`'s gain cover `dst`'s shortfall?
  Economic gain never answers for an ecological shortfall; same basin; source class at
  least the target's; target replaceable within the basin's
  restoration horizon `H`; within the source's assignable gain and the target's open
  obligation. -/
def coverOK (H r : Nat) (src dst : Acct) (amt : Nat) : Bool :=
  decide (dst.kind ≠ 0 ∨ src.kind = 0) && decide (src.basin = dst.basin) &&
    decide (dst.cls ≤ src.cls) &&
    decide (dst.repl ≤ H) &&
    decide (0 < amt) && decide (amt ≤ assignable r src) && decide (amt ≤ openOb dst)

def applyCover (H r : Nat) (src dst : Acct) (amt : Nat) : Acct × Acct :=
  if coverOK H r src dst amt then
    ({ src with out := src.out + amt }, { dst with cover := dst.cover + amt })
  else (src, dst)

/-- L5a. Like for like: gain from a lower condition class never covers a higher class. -/
theorem lower_class_cannot_cover (H r : Nat) (src dst : Acct) (amt : Nat)
    (h : src.cls < dst.cls) : applyCover H r src dst amt = (src, dst) := by
  have : coverOK H r src dst amt = false := by
    unfold coverOK
    have : ¬ dst.cls ≤ src.cls := by omega
    simp [this]
  simp [applyCover, this]

/-- L5b. In basin: gain in one basin never covers a shortfall in another. -/
theorem other_basin_cannot_cover (H r : Nat) (src dst : Acct) (amt : Nat)
    (h : src.basin ≠ dst.basin) : applyCover H r src dst amt = (src, dst) := by
  have : coverOK H r src dst amt = false := by
    unfold coverOK; simp [h]
  simp [applyCover, this]

/-- L5c. The economy balances against the ecological ledger: economic gain never covers an
  ecological shortfall, whatever the classes. (Ecological gain may still answer for an
  economic shortfall in the same basin, under the other rules.) -/
theorem economic_cannot_cover_ecological (H r : Nat) (src dst : Acct) (amt : Nat)
    (hd : dst.kind = 0) (hs : src.kind ≠ 0) : applyCover H r src dst amt = (src, dst) := by
  have : coverOK H r src dst amt = false := by
    unfold coverOK; simp [hd, hs]
  simp [applyCover, this]

/-- L6. Irreversibles: a node whose replacement time exceeds the restoration horizon can
  never be covered, by any source, in any amount. -/
theorem irreversible_cannot_be_covered (H r : Nat) (src dst : Acct) (amt : Nat)
    (h : H < dst.repl) : applyCover H r src dst amt = (src, dst) := by
  have : coverOK H r src dst amt = false := by
    unfold coverOK
    have : ¬ dst.repl ≤ H := by omega
    simp [this]
  simp [applyCover, this]

/-- L4a. Double entry at the pair: the units leaving the source equal the units arriving. -/
theorem cover_conserved (H r : Nat) (src dst : Acct) (amt : Nat) :
    (applyCover H r src dst amt).1.out + dst.cover =
      src.out + (applyCover H r src dst amt).2.cover := by
  unfold applyCover; split <;> simp <;> omega

/-- L4b. Gain is single-use: a source never assigns more than its gain net of reserve. -/
theorem no_overspend (H r : Nat) (src dst : Acct) (amt : Nat)
    (h : src.out ≤ gain src - reserve r src) :
    (applyCover H r src dst amt).1.out ≤ gain src - reserve r src := by
  unfold applyCover
  split
  · rename_i hok
    unfold coverOK at hok
    simp only [Bool.and_eq_true, decide_eq_true_eq] at hok
    have h5 := hok.1.2
    unfold assignable at h5
    simp only
    omega
  · exact h

/-- L4c. No over-cover: cover never exceeds the shortfall it answers. -/
theorem no_overcover (H r : Nat) (src dst : Acct) (amt : Nat)
    (h : dst.cover ≤ shortfall dst) :
    (applyCover H r src dst amt).2.cover ≤ shortfall dst := by
  unfold applyCover
  split
  · rename_i hok
    unfold coverOK at hok
    simp only [Bool.and_eq_true, decide_eq_true_eq] at hok
    have h6 := hok.2
    unfold openOb at h6
    simp only
    omega
  · exact h

/-- L4d. The balancing identity for one node: shortfall = applied cover + open obligation. -/
theorem balance_identity (a : Acct) :
    shortfall a = min a.cover (shortfall a) + openOb a := by
  unfold openOb; omega

/-- Recognised gain splits exactly into reserve, assigned and assignable. -/
theorem gain_split (r : Nat) (a : Acct) (h : a.out ≤ gain a - reserve r a)
    (hr : r ≤ 10000) :
    gain a = reserve r a + a.out + assignable r a := by
  have hres : reserve r a ≤ gain a := by
    unfold reserve
    apply Nat.div_le_of_le_mul
    have := Nat.mul_le_mul_left (gain a) hr
    rw [Nat.mul_comm 10000 (gain a)]
    exact this
  unfold assignable; omega

/-- A node that is drawn below its recognised level carries its own shortfall: having
  assigned gain elsewhere gives no relief. -/
theorem source_drawdown_shows (a : Acct) (h : a.node.x < a.node.w) : 0 < shortfall a := by
  unfold shortfall; omega

/-! ## 3. A whole ledger: any sequence of cover attempts -/

/-- A ledger is a total map from node index to account. -/
abbrev Ledger := Nat → Acct

def upd (L : Ledger) (i : Nat) (a : Acct) : Ledger := fun k => if k = i then a else L k

/-- One cover attempt `(source, target, amount)`. Self-cover is ignored. -/
def attempt (H r : Nat) (L : Ledger) (t : Nat × Nat × Nat) : Ledger :=
  if t.1 = t.2.1 then L
  else
    let p := applyCover H r (L t.1) (L t.2.1) t.2.2
    upd (upd L t.1 p.1) t.2.1 p.2

def attempts (H r : Nat) (L : Ledger) (ts : List (Nat × Nat × Nat)) : Ledger :=
  ts.foldl (attempt H r) L

theorem applyCover_fst_static (H r : Nat) (s d : Acct) (amt : Nat) :
    (applyCover H r s d amt).1.node = s.node ∧ (applyCover H r s d amt).1.base = s.base ∧
    (applyCover H r s d amt).1.cls = s.cls ∧ (applyCover H r s d amt).1.basin = s.basin ∧
    (applyCover H r s d amt).1.repl = s.repl ∧ (applyCover H r s d amt).1.cover = s.cover ∧
    (applyCover H r s d amt).1.kind = s.kind := by
  unfold applyCover; split <;> simp

theorem applyCover_snd_static (H r : Nat) (s d : Acct) (amt : Nat) :
    (applyCover H r s d amt).2.node = d.node ∧ (applyCover H r s d amt).2.base = d.base ∧
    (applyCover H r s d amt).2.cls = d.cls ∧ (applyCover H r s d amt).2.basin = d.basin ∧
    (applyCover H r s d amt).2.repl = d.repl ∧ (applyCover H r s d amt).2.out = d.out ∧
    (applyCover H r s d amt).2.kind = d.kind := by
  unfold applyCover; split <;> simp

/-- Cover attempts never change a node's physical state or its static attributes. -/
theorem attempt_static (H r : Nat) (L : Ledger) (t : Nat × Nat × Nat) (k : Nat) :
    (attempt H r L t k).node = (L k).node ∧ (attempt H r L t k).base = (L k).base ∧
    (attempt H r L t k).cls = (L k).cls ∧ (attempt H r L t k).basin = (L k).basin ∧
    (attempt H r L t k).repl = (L k).repl ∧ (attempt H r L t k).kind = (L k).kind := by
  unfold attempt
  split
  · simp
  · rename_i hne
    simp only [upd]
    have a := applyCover_fst_static H r (L t.1) (L t.2.1) t.2.2
    have b := applyCover_snd_static H r (L t.1) (L t.2.1) t.2.2
    by_cases hk2 : k = t.2.1
    · subst hk2; simp [b.1, b.2.1, b.2.2.1, b.2.2.2.1, b.2.2.2.2.1, b.2.2.2.2.2.2]
    · by_cases hk1 : k = t.1
      · subst hk1; simp [hk2, a.1, a.2.1, a.2.2.1, a.2.2.2.1, a.2.2.2.2.1, a.2.2.2.2.2.2]
      · simp [hk1, hk2]

/-- The cover on node `j` changes only when `j` is the target of an accepted attempt. -/
theorem attempt_cover (H r : Nat) (L : Ledger) (t : Nat × Nat × Nat) (j : Nat) :
    (attempt H r L t j).cover =
      if t.1 ≠ t.2.1 ∧ j = t.2.1 then (applyCover H r (L t.1) (L j) t.2.2).2.cover
      else (L j).cover := by
  unfold attempt
  by_cases hne : t.1 = t.2.1
  · simp [hne]
  · simp only [hne, ite_false, upd]
    by_cases hj2 : j = t.2.1
    · subst hj2; simp [hne]
    · by_cases hj1 : j = t.1
      · subst hj1
        have a := applyCover_fst_static H r (L t.1) (L t.2.1) t.2.2
        simp [hj2, a.2.2.2.2.2.1]
      · simp [hj1, hj2]

/-- **Irreversibles, over any history.** If node `j`'s replacement time exceeds the
  restoration horizon, then no sequence of cover attempts, from any sources and in any
  amounts, changes the cover on `j`. Its obligation can only be met by its own regrowth. -/
theorem irreversible_forever (H r : Nat) (ts : List (Nat × Nat × Nat)) :
    ∀ (L : Ledger) (j : Nat), H < (L j).repl →
      (attempts H r L ts j).cover = (L j).cover := by
  induction ts with
  | nil => intro L j _; rfl
  | cons t ts ih =>
    intro L j hj
    have hs := attempt_static H r L t j
    have hrepl : H < (attempt H r L t j).repl := by rw [hs.2.2.2.2.1]; exact hj
    have h1 := ih (attempt H r L t) j hrepl
    have h2 : (attempt H r L t j).cover = (L j).cover := by
      rw [attempt_cover]
      split
      · rw [irreversible_cannot_be_covered H r _ _ _ hj]
      · rfl
    simp only [attempts, List.foldl] at *
    rw [h1, h2]

/-- **Like for like, over any history.** If every other node in the ledger is of a lower
  condition class than `j`, sits in another basin, or is economic while `j` is ecological,
  then no sequence of cover attempts
  changes the cover on `j`: no quantity of lower-class gain retires a higher-class
  obligation. (A plantation can never answer for old growth.) -/
theorem like_for_like_forever (H r : Nat) (ts : List (Nat × Nat × Nat)) :
    ∀ (L : Ledger) (j : Nat),
      (∀ i, i ≠ j → (L i).cls < (L j).cls ∨ (L i).basin ≠ (L j).basin ∨
        ((L j).kind = 0 ∧ (L i).kind ≠ 0)) →
      (attempts H r L ts j).cover = (L j).cover := by
  induction ts with
  | nil => intro L j _; rfl
  | cons t ts ih =>
    intro L j hj
    have hstat : ∀ i, i ≠ j → (attempt H r L t i).cls < (attempt H r L t j).cls ∨
        (attempt H r L t i).basin ≠ (attempt H r L t j).basin ∨
        ((attempt H r L t j).kind = 0 ∧ (attempt H r L t i).kind ≠ 0) := by
      intro i hi
      have a := attempt_static H r L t i
      have b := attempt_static H r L t j
      rw [a.2.2.1, b.2.2.1, a.2.2.2.1, b.2.2.2.1, a.2.2.2.2.2, b.2.2.2.2.2]
      exact hj i hi
    have h1 := ih (attempt H r L t) j hstat
    have h2 : (attempt H r L t j).cover = (L j).cover := by
      rw [attempt_cover]
      split
      · rename_i hc
        have hne : t.1 ≠ j := by
          intro h; exact hc.1 (by rw [h]; exact hc.2)
        rcases hj t.1 hne with hcls | hbas | hkind
        · rw [lower_class_cannot_cover H r _ _ _ hcls]
        · rw [other_basin_cannot_cover H r _ _ _ hbas]
        · rw [economic_cannot_cover_ecological H r _ _ _ hkind.1 hkind.2]
      · rfl
    simp only [attempts, List.foldl] at *
    rw [h1, h2]

/-! ### Double entry over the whole ledger -/

def sumOut (L : Ledger) : Nat → Nat
  | 0 => 0
  | n + 1 => sumOut L n + (L n).out

def sumCover (L : Ledger) : Nat → Nat
  | 0 => 0
  | n + 1 => sumCover L n + (L n).cover

theorem sumOut_upd (L : Ledger) (i : Nat) (a : Acct) :
    ∀ n, sumOut (upd L i a) n + (if i < n then (L i).out else 0) =
      sumOut L n + (if i < n then a.out else 0) := by
  intro n
  induction n with
  | zero => simp [sumOut]
  | succ n ih =>
    simp only [sumOut, upd]
    by_cases h1 : i < n
    · have h2 : i < n + 1 := by omega
      have h3 : ¬ n = i := by omega
      simp only [h1, h2, ite_true, h3, ite_false] at *
      omega
    · by_cases h2 : n = i
      · subst h2
        simp only [Nat.lt_irrefl, ite_false, Nat.lt_succ_self, ite_true] at *
        omega
      · have h3 : ¬ i < n + 1 := by omega
        simp only [h1, h3, ite_false, h2] at *
        omega

theorem sumCover_upd (L : Ledger) (i : Nat) (a : Acct) :
    ∀ n, sumCover (upd L i a) n + (if i < n then (L i).cover else 0) =
      sumCover L n + (if i < n then a.cover else 0) := by
  intro n
  induction n with
  | zero => simp [sumCover]
  | succ n ih =>
    simp only [sumCover, upd]
    by_cases h1 : i < n
    · have h2 : i < n + 1 := by omega
      have h3 : ¬ n = i := by omega
      simp only [h1, h2, ite_true, h3, ite_false] at *
      omega
    · by_cases h2 : n = i
      · subst h2
        simp only [Nat.lt_irrefl, ite_false, Nat.lt_succ_self, ite_true] at *
        omega
      · have h3 : ¬ i < n + 1 := by omega
        simp only [h1, h3, ite_false, h2] at *
        omega

/-- One attempt between nodes inside the ledger keeps `assigned - cover` fixed. -/
theorem attempt_double_entry (H r : Nat) (L : Ledger) (t : Nat × Nat × Nat) (n : Nat)
    (h1 : t.1 < n) (h2 : t.2.1 < n) :
    sumOut (attempt H r L t) n + sumCover L n = sumOut L n + sumCover (attempt H r L t) n := by
  unfold attempt
  by_cases hne : t.1 = t.2.1
  · simp [hne]
  · simp only [hne, ite_false]
    have fs := applyCover_fst_static H r (L t.1) (L t.2.1) t.2.2
    have sn := applyCover_snd_static H r (L t.1) (L t.2.1) t.2.2
    have cons := cover_conserved H r (L t.1) (L t.2.1) t.2.2
    -- abbreviations
    have o1 := sumOut_upd L t.1 (applyCover H r (L t.1) (L t.2.1) t.2.2).1 n
    have o2 := sumOut_upd (upd L t.1 (applyCover H r (L t.1) (L t.2.1) t.2.2).1) t.2.1
      (applyCover H r (L t.1) (L t.2.1) t.2.2).2 n
    have c1 := sumCover_upd L t.1 (applyCover H r (L t.1) (L t.2.1) t.2.2).1 n
    have c2 := sumCover_upd (upd L t.1 (applyCover H r (L t.1) (L t.2.1) t.2.2).1) t.2.1
      (applyCover H r (L t.1) (L t.2.1) t.2.2).2 n
    have hu : upd L t.1 (applyCover H r (L t.1) (L t.2.1) t.2.2).1 t.2.1 = L t.2.1 := by
      simp only [upd]
      have : ¬ t.2.1 = t.1 := fun h => hne h.symm
      simp [this]
    simp only [h1, h2, ite_true, hu] at o1 o2 c1 c2
    rw [fs.2.2.2.2.2.1] at c1
    rw [sn.2.2.2.2.2.1] at o2
    omega

/-- **Double entry over any history.** For any sequence of cover attempts among the first
  `n` nodes, total gain assigned out and total cover applied move together: cover is never
  created from nothing and assigned gain never vanishes. -/
theorem ledger_double_entry (H r : Nat) (n : Nat) (ts : List (Nat × Nat × Nat))
    (hts : ∀ t ∈ ts, t.1 < n ∧ t.2.1 < n) :
    ∀ L : Ledger,
      sumOut (attempts H r L ts) n + sumCover L n = sumOut L n + sumCover (attempts H r L ts) n := by
  induction ts with
  | nil => intro L; rfl
  | cons t ts ih =>
    intro L
    have ht := hts t (List.mem_cons_self ..)
    have hts' : ∀ t ∈ ts, t.1 < n ∧ t.2.1 < n := fun t' h => hts t' (List.mem_cons_of_mem _ h)
    have e1 := attempt_double_entry H r L t n ht.1 ht.2
    have e2 := ih hts' (attempt H r L t)
    simp only [attempts, List.foldl] at *
    omega

/-- Starting from a clean ledger (nothing assigned, nothing covered), the books always
  balance: total assigned gain equals total applied cover. -/
theorem clean_ledger_balances (H r : Nat) (n : Nat) (ts : List (Nat × Nat × Nat))
    (hts : ∀ t ∈ ts, t.1 < n ∧ t.2.1 < n) (L : Ledger)
    (h0 : sumOut L n = 0) (h1 : sumCover L n = 0) :
    sumOut (attempts H r L ts) n = sumCover (attempts H r L ts) n := by
  have := ledger_double_entry H r n ts hts L
  omega

/-! ## 4. Shared test vectors (also checked by the Python suite) -/

def view (n : Node) : Nat × Nat × Nat := (n.h, n.w, n.x)

-- V1: steady growth, V = 2: gain is recognised only after it persists.
#eval view (run 2 none 100 [some 110, some 120, some 130, some 130, some 130])
-- V2: degrade then restore, V = 1: nothing is earned.
#eval view (run 1 none 100 [some 40, some 70, some 100, some 100, some 100])
-- V3: spike that does not persist, V = 2.
#eval view (run 2 none 100 [some 150, some 100, some 100, some 100])
-- V4: ceiling of 10 per period, V = 1.
#eval view (run 1 (some 10) 100 [some 500, some 500, some 500])
-- V5: missing readings do not vest, V = 1.
#eval view (run 1 none 100 [some 120, none, none, some 120, some 120])
-- V6: drawdown after recognition leaves a shortfall, V = 1.
#eval view (run 1 none 100 [some 120, some 120, some 90])
-- V7: dip inside a growth path, V = 2.
#eval view (run 2 none 100 [some 120, some 115, some 125, some 125, some 125])

/-- Two accounts for the cover vectors: a class-5 old-growth node and a class-2 plantation. -/
def acct (w x base cls basin repl : Nat) : Acct :=
  { node := { h := w, w := w, win := [x], x := x }, base := base, cls := cls, basin := basin,
    kind := 0, repl := repl, cover := 0, out := 0 }

def viewPair (p : Acct × Acct) : Nat × Nat := (p.1.out, p.2.cover)

-- C1: same class, same basin, replaceable: accepted in full (reserve 10%: assignable 90).
#eval viewPair (applyCover 50 1000 (acct 200 200 100 3 1 10) (acct 100 60 100 3 1 10) 40)
-- C2: plantation (class 2) gain offered against old growth (class 5): refused.
#eval viewPair (applyCover 50 1000 (acct 200 200 100 2 1 10) (acct 100 60 100 5 1 10) 40)
-- C3: other basin: refused.
#eval viewPair (applyCover 50 1000 (acct 200 200 100 5 2 10) (acct 100 60 100 5 1 10) 40)
-- C4: target irreversible (replacement 300 > horizon 50): refused.
#eval viewPair (applyCover 50 1000 (acct 200 200 100 5 1 10) (acct 100 60 100 5 1 300) 40)
-- C5: more than the assignable gain (90): refused.
#eval viewPair (applyCover 50 1000 (acct 200 200 100 5 1 10) (acct 300 100 100 3 1 10) 91)
-- C7: economic gain (kind 1) offered against an ecological shortfall (kind 0): refused.
#eval viewPair (applyCover 50 1000 ({ acct 200 200 100 5 1 10 with kind := 1 }) (acct 100 60 100 3 1 10) 40)
-- C6: more than the open obligation (40): refused.
#eval viewPair (applyCover 50 1000 (acct 200 200 100 5 1 10) (acct 100 60 100 3 1 10) 41)

/-! ## 5. Axiom audit: every headline theorem depends only on Lean's standard axioms. -/
#print axioms no_gain_below_baseline
#print axioms step_persistence
#print axioms run_ceiling
#print axioms run_bounds
#print axioms irreversible_forever
#print axioms like_for_like_forever
#print axioms economic_cannot_cover_ecological
#print axioms ledger_double_entry
#print axioms clean_ledger_balances
#print axioms no_overspend
#print axioms no_overcover
#print axioms gain_split

end StandingLedger
