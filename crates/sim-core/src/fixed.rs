/// Deterministic Q22.10 fixed-point arithmetic (`1.0 == 1024`).
///
/// Zero floating-point operations occur inside the simulation tick so that
/// native (`x86_64`), WASM (`wasm32`), and any future engine target produce
/// bit-identical results.
#[derive(Copy, Clone, Debug, Default, PartialEq, Eq, PartialOrd, Ord, Hash)]
#[repr(transparent)]
pub struct Fx(pub i32);

impl Fx {
    pub const SHIFT: i32 = 10;
    pub const SCALE: i32 = 1 << Self::SHIFT; // 1024
    pub const ZERO: Fx = Fx(0);
    pub const ONE: Fx = Fx(Self::SCALE);
    pub const HALF: Fx = Fx(Self::SCALE / 2);

    /// Full circle in fixed angle units (`0..4096` represents `0..2*PI`).
    pub const ANGLE_FULL: i32 = 4096;
    pub const ANGLE_MASK: i32 = Self::ANGLE_FULL - 1;

    #[inline]
    pub const fn from_int(v: i32) -> Self {
        Fx(v << Self::SHIFT)
    }

    #[inline]
    pub const fn from_ratio(num: i32, den: i32) -> Self {
        if den == 0 {
            return Fx::ZERO;
        }
        Fx((((num as i64) << Self::SHIFT) / (den as i64)) as i32)
    }

    /// Boundary helper for converting host/ABI f32 inputs into fixed-point.
    /// Never called from inside the deterministic tick step.
    #[inline]
    pub fn from_f32(v: f32) -> Self {
        if !v.is_finite() {
            return Fx::ZERO;
        }
        let scaled = (v * (Self::SCALE as f32)).round();
        let clamped = scaled.clamp((i32::MIN + 1) as f32, (i32::MAX - 1) as f32);
        Fx(clamped as i32)
    }

    #[inline]
    pub fn to_f32(self) -> f32 {
        (self.0 as f32) / (Self::SCALE as f32)
    }

    #[inline]
    pub const fn to_int_trunc(self) -> i32 {
        self.0 >> Self::SHIFT
    }

    #[inline]
    pub const fn raw(self) -> i32 {
        self.0
    }

    #[inline]
    pub const fn from_raw(raw: i32) -> Self {
        Fx(raw)
    }

    #[inline]
    pub const fn add(self, rhs: Self) -> Self {
        Fx(self.0.saturating_add(rhs.0))
    }

    #[inline]
    pub const fn sub(self, rhs: Self) -> Self {
        Fx(self.0.saturating_sub(rhs.0))
    }

    #[inline]
    pub const fn neg(self) -> Self {
        Fx(self.0.saturating_neg())
    }

    #[inline]
    pub const fn mul(self, rhs: Self) -> Self {
        let prod = (self.0 as i64) * (rhs.0 as i64);
        Fx((prod >> Self::SHIFT) as i32)
    }

    #[inline]
    pub const fn div(self, rhs: Self) -> Self {
        if rhs.0 == 0 {
            return Fx::ZERO;
        }
        let num = (self.0 as i64) << Self::SHIFT;
        Fx((num / (rhs.0 as i64)) as i32)
    }

    #[inline]
    pub const fn abs(self) -> Self {
        Fx(self.0.saturating_abs())
    }

    #[inline]
    pub const fn min(self, rhs: Self) -> Self {
        if self.0 < rhs.0 {
            self
        } else {
            rhs
        }
    }

    #[inline]
    pub const fn max(self, rhs: Self) -> Self {
        if self.0 > rhs.0 {
            self
        } else {
            rhs
        }
    }

    #[inline]
    pub const fn clamp(self, lo: Self, hi: Self) -> Self {
        self.max(lo).min(hi)
    }

    /// Squared distance in raw `Fx` squared units (`(dx^2 + dy^2)` in `i64`).
    #[inline]
    pub const fn dist_sq_i64(dx: Self, dy: Self) -> i64 {
        let x = dx.0 as i64;
        let y = dy.0 as i64;
        x * x + y * y
    }

    /// Compare Euclidean distance to a fixed-point threshold without `sqrt`.
    #[inline]
    pub const fn within_dist(dx: Self, dy: Self, radius: Self) -> bool {
        if radius.0 < 0 {
            return false;
        }
        let r = radius.0 as i64;
        Self::dist_sq_i64(dx, dy) <= r * r
    }

    /// Exact integer square root of a `u64` (floor(sqrt(n))).
    #[inline]
    pub const fn sqrt_u64(n: u64) -> u64 {
        if n == 0 {
            return 0;
        }
        let bits = 64 - n.leading_zeros();
        let shift = bits.div_ceil(2);
        let mut x = 1u64 << shift;
        loop {
            let y = (x + n / x) >> 1;
            if y >= x {
                return x;
            }
            x = y;
        }
    }

    #[inline]
    pub const fn len(dx: Self, dy: Self) -> Self {
        let sq = Self::dist_sq_i64(dx, dy) as u64;
        Fx(Self::sqrt_u64(sq) as i32)
    }

    #[inline]
    pub fn normalize(dx: Self, dy: Self) -> (Self, Self) {
        let l = Self::len(dx, dy);
        if l.0 <= 1 {
            return (Fx::ZERO, Fx::ZERO);
        }
        (dx.div(l), dy.div(l))
    }

    /// Deterministic integer `atan2(dy, dx)` returning angle in `0..4096`.
    /// Uses classic octant rational approximation accurate to ~0.3 degrees.
    pub fn angle_from_vec(dx: Self, dy: Self) -> i32 {
        let x = dx.0 as i64;
        let y = dy.0 as i64;
        if x == 0 && y == 0 {
            return 0;
        }
        let ax = x.abs();
        let ay = y.abs();
        // Map ratio in [0, 1] -> [0, 512] (0..45 deg in 4096-circle)
        // angle_octant ~= 512 * r + 138 * r * (1 - r) where r = min/max
        let (min_v, max_v, swap) = if ax >= ay {
            (ay, ax, false)
        } else {
            (ax, ay, true)
        };
        // r in Q10 (0..1024)
        let r = (min_v << 10) / max_v;
        let one_minus_r = 1024 - r;
        let oct = ((512 * r) >> 10) + ((138 * r * one_minus_r) >> 20);
        let q1 = if swap { 1024 - oct } else { oct };

        let angle = if x >= 0 && y >= 0 {
            q1
        } else if x < 0 && y >= 0 {
            2048 - q1
        } else if x < 0 && y < 0 {
            2048 + q1
        } else {
            4096 - q1
        };
        (angle as i32) & Self::ANGLE_MASK
    }

    /// Shortest signed angular delta in `[-2048, 2047]`.
    #[inline]
    pub const fn angle_diff(from: i32, to: i32) -> i32 {
        let mut d = (to - from) & Self::ANGLE_MASK;
        if d >= 2048 {
            d -= 4096;
        }
        d
    }

    /// Deterministic integer `sin` and `cos` for angle in `0..4096` using
    /// Bhaskara-style quadratic/cubic quarter-wave approximation in integer math.
    pub fn sin_cos(angle: i32) -> (Self, Self) {
        (Self::sin_angle(angle), Self::sin_angle(angle + 1024))
    }

    fn sin_angle(angle: i32) -> Self {
        let a = angle & Self::ANGLE_MASK;
        let (neg, q) = if a < 2048 { (false, a) } else { (true, a - 2048) };
        let t = if q <= 1024 { q } else { 2048 - q }; // 0..1024 for 0..PI/2
        // Bhaskara I approximation on [0, PI/2]:
        // x in [0, 1] => sin(x * PI/2) ~= (4*x*(2 - x)) / (5 - x*(2 - x))?
        // Actually Bhaskara for degrees d in [0, 180]:
        // sin(d) ~= 4*d*(180 - d) / (40500 - d*(180 - d))
        // Here q is in [0, 2048] representing [0, 180 deg]!
        let q64 = q as i64;
        let p = q64 * (2048 - q64); // max 1024^2 = 1_048_576
        // 40500 / 180^2 = 1.25 => denominator constant = 1.25 * 2048^2 = 5 * 1048576 = 5_242_880
        // So sin = (4 * p * SCALE) / (5 * 1_048_576 - p)
        let _ = t;
        let num = 4 * p * (Self::SCALE as i64);
        let den = 5_242_880_i64 - p;
        let val = (num / den) as i32;
        if neg {
            Fx(-val)
        } else {
            Fx(val)
        }
    }

    /// Convert fixed angle `0..4096` to radians `f32` at ABI boundary only.
    #[inline]
    pub fn angle_to_radians_f32(angle: i32) -> f32 {
        let a = (angle & Self::ANGLE_MASK) as f32;
        a * (std::f32::consts::TAU / (Self::ANGLE_FULL as f32))
    }
}

/// Deterministic XorShift32 PRNG (used only for minor visual/spawn tie-breaking).
#[derive(Copy, Clone, Debug)]
pub struct Rng32 {
    state: u32,
}

impl Rng32 {
    pub fn new(seed: u32) -> Self {
        Self {
            state: if seed == 0 { 0x6D2B_79F5 } else { seed },
        }
    }

    pub fn next_u32(&mut self) -> u32 {
        let mut x = self.state;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        self.state = x;
        x
    }

    /// Returns fixed-point value in `[-1.0, 1.0]`.
    pub fn next_signed_fx(&mut self) -> Fx {
        let r = (self.next_u32() & 0x7FF) as i32 - 1024;
        Fx(r)
    }
}
