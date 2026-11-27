/-!
OmegaStore.lean — formal model of OMEGA wallet financial invariants.

SCOPE (honest): proves properties of this ABSTRACT MODEL only.
It does NOT prove the Python implementation satisfies them — the
implementation mapping is tested separately (see
OMEGA_STORE_IMPLEMENTATION_MAPPING.md).

Model:
  Wallet = balance (Nat) + used txids + charge records + refunded txids.
  charge w tid amt : succeeds iff amt ≤ balance ∧ tid fresh; deducts exactly amt.
  refund w tid amt : succeeds iff ∃ recorded charge (tid,c) with amt ≤ c
                     and tid not yet refunded; credits amt back.
  Assumption: a tid appears at most once in `charges` (enforced by the
  ledger's UNIQUE idem_key in the Python implementation).
-/

structure Wallet where
  balance : Nat
  ledger : List String
  charges : List (String × Nat)
  refunds : List String
  deriving Repr

namespace Wallet

variable (w : Wallet) (tid : String) (amt : Nat)

/-- Post-charge wallet state (only reachable when guard holds). -/
def postCharge (w : Wallet) (tid : String) (amt : Nat) : Wallet :=
  { w with
    balance := w.balance - amt
    ledger  := tid :: w.ledger
    charges := (tid, amt) :: w.charges }

/-- Post-refund wallet state (only reachable when guard holds). -/
def postRefund (w : Wallet) (tid : String) (amt : Nat) : Wallet :=
  { w with
    balance := w.balance + amt
    refunds := tid :: w.refunds }

/-- Charge `amt` under transaction id `tid`. -/
def charge (w : Wallet) (tid : String) (amt : Nat) : Option Wallet :=
  if amt ≤ w.balance ∧ tid ∉ w.ledger then some (postCharge w tid amt) else none

/-- Refund `amt` against a prior charge recorded under `tid`. -/
noncomputable def refund (w : Wallet) (tid : String) (amt : Nat) : Option Wallet := by
  classical
  exact if (∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c) ∧ tid ∉ w.refunds
    then some (postRefund w tid amt) else none

/-- Successful charge yields exactly postCharge. -/
theorem charge_eq (h : amt ≤ w.balance ∧ tid ∉ w.ledger) :
    charge w tid amt = some (postCharge w tid amt) := by
  simp only [charge]; rw [if_pos h]

/-- Failed charge returns none. -/
theorem charge_none (h : ¬ (amt ≤ w.balance ∧ tid ∉ w.ledger)) :
    charge w tid amt = none := by
  simp only [charge]; rw [if_neg h]

/-! ### Invariant A — nonnegative balance & exact deduction -/

/-- A1: post-charge balance ≤ pre-charge balance (never increases, Nat ≥ 0). -/
theorem charge_balance_le (h : amt ≤ w.balance ∧ tid ∉ w.ledger) :
    (postCharge w tid amt).balance ≤ w.balance := by
  show w.balance - amt ≤ w.balance
  exact Nat.sub_le _ _

/-- A2 (Invariant B — exact charge): balance' + amt = balance. -/
theorem charge_exact (h : amt ≤ w.balance ∧ tid ∉ w.ledger) :
    (postCharge w tid amt).balance + amt = w.balance := by
  show w.balance - amt + amt = w.balance
  exact Nat.sub_add_cancel h.1

/-- A3: every successful charge produces postCharge (which has balance ≤ old). -/
theorem charge_success_shape (h : amt ≤ w.balance ∧ tid ∉ w.ledger) :
    ∃ w', charge w tid amt = some w' ∧ w'.balance ≤ w.balance := by
  refine ⟨postCharge w tid amt, charge_eq w tid amt h, charge_balance_le w tid amt h⟩

/-- A4: failed charge cannot debit — result is none. -/
theorem charge_fail_none (h : ¬ (amt ≤ w.balance ∧ tid ∉ w.ledger)) :
    charge w tid amt = none := charge_none w tid amt h

/-! ### Invariant C — idempotency -/

/-- After a successful charge, re-charging the same tid fails. -/
theorem charge_idempotent (h : amt ≤ w.balance ∧ tid ∉ w.ledger) :
    charge (postCharge w tid amt) tid amt = none := by
  apply charge_none
  intro hc
  exact hc.2 (List.mem_cons_self)

/-! ### Invariants D & E — refund limit & uniqueness -/

/-- Successful refund yields exactly postRefund. -/
theorem refund_eq
    (h : (∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c) ∧ tid ∉ w.refunds) :
    refund w tid amt = some (postRefund w tid amt) := by
  simp only [refund]; rw [if_pos h]

/-- Failed refund returns none. -/
theorem refund_none
    (h : ¬ ((∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c) ∧ tid ∉ w.refunds)) :
    refund w tid amt = none := by
  classical
  simp only [refund]; rw [if_neg h]

/-- D (refund limit): a successful refund requires a recorded charge (tid,c)
    with amt ≤ c — refund cannot exceed the original charge. -/
theorem refund_bounded_by_charge
    (h : (∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c) ∧ tid ∉ w.refunds) :
    ∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c := h.1

/-- E (refund uniqueness): after a successful refund, refunding same tid fails. -/
theorem refund_unique
    (h : (∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c) ∧ tid ∉ w.refunds) :
    refund (postRefund w tid amt) tid amt = none := by
  apply refund_none
  intro hc
  exact hc.2 (List.mem_cons_self)

/-- Refund credits exactly amt. -/
theorem refund_exact
    (h : (∃ c, (tid, c) ∈ w.charges ∧ amt ≤ c) ∧ tid ∉ w.refunds) :
    (postRefund w tid amt).balance = w.balance + amt := rfl

/-! ### Invariant F — order-payment consistency -/

/-- A successful charge always records (tid, amt) in the charge ledger —
    a completed charge cannot exist without its payment record. -/
theorem charge_records_payment (h : amt ≤ w.balance ∧ tid ∉ w.ledger) :
    (tid, amt) ∈ (postCharge w tid amt).charges :=
  List.mem_cons_self

/-! ### Invariant G — account isolation -/

/-- Charging wallet A leaves wallet B completely untouched. -/
def chargePair (p : Wallet × Wallet) (tid : String) (amt : Nat) :
    Option (Wallet × Wallet) :=
  match charge p.1 tid amt with
  | some w' => some (w', p.2)
  | none   => none

theorem chargePair_preserves_second
    (p : Wallet × Wallet) (tid : String) (amt : Nat)
    (h : chargePair p tid amt = some q) : q.2 = p.2 := by
  unfold chargePair at h
  cases hc : charge p.1 tid amt with
  | none => simp [hc] at h
  | some w' => simp [hc] at h; cases h; rfl

/-! Negative boundary example: over-balance charge MUST return none. -/

example : charge { balance := 0, ledger := [], charges := [], refunds := [] }
    "t" 5 = none := by
  apply charge_none
  intro h
  exact absurd h.1 (by decide)

end Wallet

#print axioms Wallet.charge_exact
#print axioms Wallet.charge_idempotent
#print axioms Wallet.refund_unique
#print axioms Wallet.charge_records_payment
#print axioms Wallet.chargePair_preserves_second
