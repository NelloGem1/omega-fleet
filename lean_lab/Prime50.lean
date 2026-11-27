-- OMEGA edu-audit: kernel-checked verification of primes 2..50
-- Scope honesty: verifies a DECIDABLE bounded encoding — "n has no
-- divisor d with 2 <= d < n" — over the finite range. This is NOT a
-- proof of the general prime-number theorem; it kernel-checks that the
-- computed survivor set equals the literal expected list.

def isPrimeB (n : Nat) : Bool :=
  n >= 2 && (List.range' 2 (n - 2)).all (fun d => n % d != 0)

def primesTo50 : List Nat := (List.range' 2 49).filter isPrimeB

-- 1. survivor set equals expected literal list
example : primesTo50 = [2,3,5,7,11,13,17,19,23,29,31,37,41,43,47] := by decide

-- 2. count is 15
example : primesTo50.length = 15 := by decide

-- 3. every survivor passes the bounded-primality test
example : primesTo50.all isPrimeB = true := by decide

-- 4. every non-survivor in 2..50 fails it (34 composites detected)
example : ((List.range' 2 49).filter (fun n => !isPrimeB n)).length = 34 := by decide

-- 5. spot kernel-checks on boundary values
example : isPrimeB 2 = true := by decide
example : isPrimeB 1 = false := by decide
example : isPrimeB 49 = false := by decide   -- 49 = 7*7 must be eliminated
example : isPrimeB 47 = true := by decide    -- largest prime <= 50
