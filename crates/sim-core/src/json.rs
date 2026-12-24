//! Zero-dependency deterministic JSON parser and writer for `sim-core`.
//!
//! All numeric literals are preserved as exact decimal strings / `i64` integers
//! so fixed-point `Fx` (Q22.10) values parse identically on x86_64 and WASM
//! without touching IEEE-754 floating-point math.

use crate::fixed::Fx;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum JsonValue {
    Null,
    Bool(bool),
    /// Exact integer value plus raw decimal string (for fixed-point parsing).
    Num(i64, String),
    Str(String),
    Arr(Vec<JsonValue>),
    Obj(Vec<(String, JsonValue)>),
}

impl JsonValue {
    pub fn as_bool(&self) -> Option<bool> {
        match self {
            JsonValue::Bool(b) => Some(*b),
            _ => None,
        }
    }

    pub fn as_i64(&self) -> Option<i64> {
        match self {
            JsonValue::Num(i, raw) => {
                if raw.contains('.') || raw.contains('e') || raw.contains('E') {
                    // Truncate decimal representation deterministically.
                    parse_int_prefix(raw)
                } else {
                    Some(*i)
                }
            }
            _ => None,
        }
    }

    pub fn as_i32(&self) -> Option<i32> {
        self.as_i64().map(|v| v.clamp(i32::MIN as i64, i32::MAX as i64) as i32)
    }

    pub fn as_u32(&self) -> Option<u32> {
        self.as_i64().map(|v| v.clamp(0, u32::MAX as i64) as u32)
    }

    pub fn as_u16(&self) -> Option<u16> {
        self.as_i64().map(|v| v.clamp(0, u16::MAX as i64) as u16)
    }

    pub fn as_u8(&self) -> Option<u8> {
        self.as_i64().map(|v| v.clamp(0, u8::MAX as i64) as u8)
    }

    pub fn as_fx(&self) -> Option<Fx> {
        match self {
            JsonValue::Num(_, raw) => parse_fx(raw),
            _ => None,
        }
    }

    pub fn as_str(&self) -> Option<&str> {
        match self {
            JsonValue::Str(s) => Some(s.as_str()),
            _ => None,
        }
    }

    pub fn as_arr(&self) -> Option<&[JsonValue]> {
        match self {
            JsonValue::Arr(a) => Some(a.as_slice()),
            _ => None,
        }
    }

    pub fn as_obj(&self) -> Option<&[(String, JsonValue)]> {
        match self {
            JsonValue::Obj(o) => Some(o.as_slice()),
            _ => None,
        }
    }

    pub fn get(&self, key: &str) -> Option<&JsonValue> {
        match self {
            JsonValue::Obj(entries) => {
                for (k, v) in entries {
                    if k == key {
                        return Some(v);
                    }
                }
                None
            }
            _ => None,
        }
    }

    pub fn get_fx(&self, key: &str) -> Option<Fx> {
        self.get(key).and_then(|v| v.as_fx())
    }

    pub fn get_i32(&self, key: &str) -> Option<i32> {
        self.get(key).and_then(|v| v.as_i32())
    }

    pub fn get_u32(&self, key: &str) -> Option<u32> {
        self.get(key).and_then(|v| v.as_u32())
    }

    pub fn get_u16(&self, key: &str) -> Option<u16> {
        self.get(key).and_then(|v| v.as_u16())
    }

    pub fn get_u8(&self, key: &str) -> Option<u8> {
        self.get(key).and_then(|v| v.as_u8())
    }

    pub fn get_bool(&self, key: &str) -> Option<bool> {
        self.get(key).and_then(|v| v.as_bool())
    }

    pub fn get_str(&self, key: &str) -> Option<&str> {
        self.get(key).and_then(|v| v.as_str())
    }

    pub fn to_json_string(&self) -> String {
        let mut out = String::with_capacity(64);
        self.write_to(&mut out);
        out
    }

    pub fn write_to(&self, out: &mut String) {
        match self {
            JsonValue::Null => out.push_str("null"),
            JsonValue::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
            JsonValue::Num(_, raw) => out.push_str(raw),
            JsonValue::Str(s) => write_json_str(out, s),
            JsonValue::Arr(items) => {
                out.push('[');
                for (i, item) in items.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    item.write_to(out);
                }
                out.push(']');
            }
            JsonValue::Obj(entries) => {
                out.push('{');
                for (i, (k, v)) in entries.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    write_json_str(out, k);
                    out.push(':');
                    v.write_to(out);
                }
                out.push('}');
            }
        }
    }
}

/// Deterministic string -> `Fx` (Q22.10) parser using pure integer math.
pub fn parse_fx(raw: &str) -> Option<Fx> {
    let s = raw.trim();
    if s.is_empty() {
        return None;
    }
    let bytes = s.as_bytes();
    let mut idx = 0;
    let neg = if bytes[idx] == b'-' {
        idx += 1;
        true
    } else if bytes[idx] == b'+' {
        idx += 1;
        false
    } else {
        false
    };

    let mut int_part: i64 = 0;
    let mut saw_digit = false;
    while idx < bytes.len() && bytes[idx].is_ascii_digit() {
        saw_digit = true;
        int_part = int_part.saturating_mul(10).saturating_add((bytes[idx] - b'0') as i64);
        idx += 1;
    }

    let mut frac_num: i64 = 0;
    let mut frac_den: i64 = 1;
    if idx < bytes.len() && bytes[idx] == b'.' {
        idx += 1;
        while idx < bytes.len() && bytes[idx].is_ascii_digit() {
            saw_digit = true;
            if frac_den < 1_000_000 {
                frac_num = frac_num * 10 + (bytes[idx] - b'0') as i64;
                frac_den *= 10;
            }
            idx += 1;
        }
    }

    if !saw_digit {
        return None;
    }

    // Q22.10 conversion: round half away from zero.
    let scaled_int = int_part.saturating_mul(Fx::SCALE as i64);
    let scaled_frac = (frac_num.saturating_mul(Fx::SCALE as i64) + frac_den / 2) / frac_den;
    let mut raw_fx = scaled_int.saturating_add(scaled_frac);
    if neg {
        raw_fx = raw_fx.saturating_neg();
    }
    let clamped = raw_fx.clamp((i32::MIN + 1) as i64, (i32::MAX - 1) as i64) as i32;
    Some(Fx::from_raw(clamped))
}

fn parse_int_prefix(raw: &str) -> Option<i64> {
    let s = raw.trim();
    let end = s.find(|c: char| c == '.' || c == 'e' || c == 'E').unwrap_or(s.len());
    s[..end].parse::<i64>().ok()
}

/// Format an `Fx` value deterministically as a decimal string with 3 fractional digits.
pub fn write_fx(out: &mut String, v: Fx) {
    let mut raw = v.raw() as i64;
    if raw < 0 {
        out.push('-');
        raw = -raw;
    }
    let int_part = raw >> Fx::SHIFT;
    let rem = raw & ((1 << Fx::SHIFT) - 1);
    let milli = (rem * 1000 + (Fx::SCALE as i64) / 2) >> Fx::SHIFT;
    if milli == 1000 {
        push_i64(out, int_part + 1);
    } else {
        push_i64(out, int_part);
        if milli > 0 {
            out.push('.');
            if milli < 100 {
                out.push('0');
            }
            if milli < 10 {
                out.push('0');
            }
            let mut m = milli;
            // Trim trailing zeros cleanly.
            let mut buf = [0u8; 3];
            buf[0] = b'0' + ((m / 100) as u8);
            m %= 100;
            buf[1] = b'0' + ((m / 10) as u8);
            buf[2] = b'0' + ((m % 10) as u8);
            let mut end = 3;
            while end > 1 && buf[end - 1] == b'0' {
                end -= 1;
            }
            if buf[0] != b'0' || end > 1 {
                for b in &buf[..end] {
                    out.push(*b as char);
                }
            } else {
                out.push('0');
            }
        }
    }
}

pub fn format_fx(v: Fx) -> String {
    let mut out = String::with_capacity(16);
    write_fx(&mut out, v);
    out
}

pub fn write_json_str(out: &mut String, s: &str) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str("\\u00");
                let b = c as u8;
                out.push(hex_nibble(b >> 4));
                out.push(hex_nibble(b & 0x0f));
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn hex_nibble(n: u8) -> char {
    match n {
        0..=9 => (b'0' + n) as char,
        _ => (b'a' + (n - 10)) as char,
    }
}

fn push_i64(out: &mut String, mut n: i64) {
    if n == 0 {
        out.push('0');
        return;
    }
    if n < 0 {
        out.push('-');
        n = n.saturating_neg();
    }
    let mut buf = [0u8; 20];
    let mut i = 0;
    while n > 0 {
        buf[i] = b'0' + ((n % 10) as u8);
        n /= 10;
        i += 1;
    }
    while i > 0 {
        i -= 1;
        out.push(buf[i] as char);
    }
}

pub fn push_i32(out: &mut String, n: i32) {
    push_i64(out, n as i64);
}

pub fn parse_json(input: &str) -> Result<JsonValue, String> {
    let mut parser = Parser {
        bytes: input.as_bytes(),
        pos: 0,
    };
    parser.skip_ws();
    let val = parser.parse_value(0)?;
    parser.skip_ws();
    if parser.pos != parser.bytes.len() {
        return Err(format!("trailing characters at byte {}", parser.pos));
    }
    Ok(val)
}

struct Parser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> Parser<'a> {
    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() {
            match self.bytes[self.pos] {
                b' ' | b'\t' | b'\r' | b'\n' => self.pos += 1,
                _ => break,
            }
        }
    }

    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.pos).copied()
    }

    fn parse_value(&mut self, depth: usize) -> Result<JsonValue, String> {
        if depth > 64 {
            return Err("JSON nesting too deep".to_string());
        }
        self.skip_ws();
        match self.peek() {
            Some(b'n') => {
                self.expect_bytes(b"null")?;
                Ok(JsonValue::Null)
            }
            Some(b't') => {
                self.expect_bytes(b"true")?;
                Ok(JsonValue::Bool(true))
            }
            Some(b'f') => {
                self.expect_bytes(b"false")?;
                Ok(JsonValue::Bool(false))
            }
            Some(b'"') => Ok(JsonValue::Str(self.parse_string()?)),
            Some(b'[') => self.parse_array(depth + 1),
            Some(b'{') => self.parse_object(depth + 1),
            Some(b'-') | Some(b'0'..=b'9') => self.parse_number(),
            Some(c) => Err(format!("unexpected byte '{}' at {}", c as char, self.pos)),
            None => Err("unexpected end of JSON".to_string()),
        }
    }

    fn expect_bytes(&mut self, expected: &[u8]) -> Result<(), String> {
        if self.bytes.len() - self.pos < expected.len() {
            return Err(format!("unexpected EOF at {}", self.pos));
        }
        if &self.bytes[self.pos..self.pos + expected.len()] != expected {
            return Err(format!("expected literal at {}", self.pos));
        }
        self.pos += expected.len();
        Ok(())
    }

    fn parse_string(&mut self) -> Result<String, String> {
        if self.peek() != Some(b'"') {
            return Err(format!("expected '\"' at {}", self.pos));
        }
        self.pos += 1;
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.bytes[self.pos];
            self.pos += 1;
            if b == b'"' {
                return Ok(out);
            }
            if b == b'\\' {
                if self.pos >= self.bytes.len() {
                    return Err("unterminated escape".to_string());
                }
                let esc = self.bytes[self.pos];
                self.pos += 1;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{0008}'),
                    b'f' => out.push('\u{000c}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        if self.pos + 4 > self.bytes.len() {
                            return Err("short unicode escape".to_string());
                        }
                        let hex = std::str::from_utf8(&self.bytes[self.pos..self.pos + 4])
                            .map_err(|_| "invalid unicode escape".to_string())?;
                        let code = u32::from_str_radix(hex, 16)
                            .map_err(|_| "invalid hex in unicode escape".to_string())?;
                        self.pos += 4;
                        if let Some(ch) = char::from_u32(code) {
                            out.push(ch);
                        }
                    }
                    _ => return Err(format!("unknown escape '\\{}'", esc as char)),
                }
            } else if b < 0x80 {
                out.push(b as char);
            } else {
                // Multi-byte UTF-8 sequence.
                let start = self.pos - 1;
                let width = if b & 0b1110_0000 == 0b1100_0000 {
                    2
                } else if b & 0b1111_0000 == 0b1110_0000 {
                    3
                } else {
                    4
                };
                let end = (start + width).min(self.bytes.len());
                let s = std::str::from_utf8(&self.bytes[start..end])
                    .map_err(|_| format!("invalid utf-8 at {}", start))?;
                out.push_str(s);
                self.pos = end;
            }
        }
        Err("unterminated string".to_string())
    }

    fn parse_number(&mut self) -> Result<JsonValue, String> {
        let start = self.pos;
        if self.peek() == Some(b'-') {
            self.pos += 1;
        }
        let mut has_digits = false;
        while let Some(b'0'..=b'9') = self.peek() {
            has_digits = true;
            self.pos += 1;
        }
        if !has_digits {
            return Err(format!("invalid number at {}", start));
        }
        if self.peek() == Some(b'.') {
            self.pos += 1;
            let mut frac_digits = false;
            while let Some(b'0'..=b'9') = self.peek() {
                frac_digits = true;
                self.pos += 1;
            }
            if !frac_digits {
                return Err(format!("invalid fraction at {}", self.pos));
            }
        }
        if matches!(self.peek(), Some(b'e') | Some(b'E')) {
            self.pos += 1;
            if matches!(self.peek(), Some(b'+') | Some(b'-')) {
                self.pos += 1;
            }
            while let Some(b'0'..=b'9') = self.peek() {
                self.pos += 1;
            }
        }
        let raw = std::str::from_utf8(&self.bytes[start..self.pos])
            .map_err(|_| "invalid number utf8".to_string())?
            .to_string();
        let int_val = parse_int_prefix(&raw).unwrap_or(0);
        Ok(JsonValue::Num(int_val, raw))
    }

    fn parse_array(&mut self, depth: usize) -> Result<JsonValue, String> {
        self.pos += 1; // '['
        let mut items = Vec::new();
        self.skip_ws();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Ok(JsonValue::Arr(items));
        }
        loop {
            let val = self.parse_value(depth)?;
            items.push(val);
            self.skip_ws();
            match self.peek() {
                Some(b',') => {
                    self.pos += 1;
                    self.skip_ws();
                }
                Some(b']') => {
                    self.pos += 1;
                    return Ok(JsonValue::Arr(items));
                }
                _ => return Err(format!("expected ',' or ']' at {}", self.pos)),
            }
        }
    }

    fn parse_object(&mut self, depth: usize) -> Result<JsonValue, String> {
        self.pos += 1; // '{'
        let mut entries = Vec::new();
        self.skip_ws();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Ok(JsonValue::Obj(entries));
        }
        loop {
            self.skip_ws();
            let key = self.parse_string()?;
            self.skip_ws();
            if self.peek() != Some(b':') {
                return Err(format!("expected ':' at {}", self.pos));
            }
            self.pos += 1;
            let val = self.parse_value(depth)?;
            entries.push((key, val));
            self.skip_ws();
            match self.peek() {
                Some(b',') => {
                    self.pos += 1;
                    self.skip_ws();
                }
                Some(b'}') => {
                    self.pos += 1;
                    return Ok(JsonValue::Obj(entries));
                }
                _ => return Err(format!("expected ',' or '}}' at {}", self.pos)),
            }
        }
    }
}
