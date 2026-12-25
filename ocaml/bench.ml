(* Idiomatic OCaml 5.5 benchmark suite: 01 | 02 | 03 | 04 *)

external monotonic_ns : unit -> int64 = "caml_keel_monotonic_ns"
external simd_ck : int64 -> int64 -> int64 = "caml_keel_simd_ck"

(* ==================== 01: Scalar & BLAKE2b ==================== *)
module B01 = struct
  let iv = [|
    0x6a09e667f3bcc908L; 0xbb67ae8584caa73bL;
    0x3c6ef372fe94f82bL; 0xa54ff53a5f1d36f1L;
    0x510e527fade682d1L; 0x9b05688c2b3e6c1fL;
    0x1f83d9abfb41bd6bL; 0x5be0cd19137e2179L;
  |]

  let sigma = [|
    [| 0; 1; 2; 3; 4; 5; 6; 7; 8; 9;10;11;12;13;14;15 |];
    [|14;10; 4; 8; 9;15;13; 6; 1;12; 0; 2;11; 7; 5; 3 |];
    [|11; 8;12; 0; 5; 2;15;13;10;14; 3; 6; 7; 1; 9; 4 |];
    [| 7; 9; 3; 1;13;12;11;14; 2; 6; 5;10; 4; 0;15; 8 |];
    [| 9; 0; 5; 7; 2; 4;10;15;14; 1;11;12; 6; 8; 3;13 |];
    [| 2;12; 6;10; 0;11; 8; 3; 4;13; 7; 5;15;14; 1; 9 |];
    [|12; 5; 1;15;14;13; 4;10; 0; 7; 6; 3; 9; 2; 8;11 |];
    [|13;11; 7;14;12; 1; 3; 9; 5; 0;15; 4; 8; 6; 2;10 |];
    [| 6;15;14; 9;11; 3; 0; 8;12; 2;13; 7; 1; 4;10; 5 |];
    [|10; 2; 8; 4; 7; 6; 1; 5;15;11; 9;14; 3;12;13; 0 |];
  |]

  let[@inline always] rotr64 x n =
    Int64.logor (Int64.shift_right_logical x n) (Int64.shift_left x (64 - n))

  let blake2b_xor_first (data : bytes) (salt : int64) : int64 =
    let h = Array.copy iv in
    h.(0) <- Int64.logxor h.(0) 0x01010020L;
    let total = Bytes.length data in
    let m = Array.make 16 0L in
    let v = Array.make 16 0L in
    let tail = Bytes.make 128 '\000' in
    let rec loop offset =
      let last = total - offset <= 128 in
      let end_pos = if last then total else offset + 128 in
      let flag = if last then -1L else 0L in
      if end_pos - offset = 128 then
        for i = 0 to 15 do m.(i) <- Bytes.get_int64_le data (offset + i * 8) done
      else begin
        Bytes.fill tail 0 128 '\000';
        Bytes.blit data offset tail 0 (end_pos - offset);
        for i = 0 to 15 do m.(i) <- Bytes.get_int64_le tail (i * 8) done
      end;
      if offset = 0 then m.(0) <- Int64.logxor m.(0) (Int64.logand salt 255L);
      for i = 0 to 7 do v.(i) <- h.(i); v.(i + 8) <- iv.(i) done;
      v.(12) <- Int64.logxor v.(12) (Int64.of_int end_pos);
      v.(14) <- Int64.logxor v.(14) flag;
      let[@inline always] g a b c d x y =
        let open Int64 in
        v.(a) <- add (add v.(a) v.(b)) x;
        v.(d) <- rotr64 (logxor v.(d) v.(a)) 32;
        v.(c) <- add v.(c) v.(d);
        v.(b) <- rotr64 (logxor v.(b) v.(c)) 24;
        v.(a) <- add (add v.(a) v.(b)) y;
        v.(d) <- rotr64 (logxor v.(d) v.(a)) 16;
        v.(c) <- add v.(c) v.(d);
        v.(b) <- rotr64 (logxor v.(b) v.(c)) 63
      in
      for r = 0 to 11 do
        let s = sigma.(r mod 10) in
        g 0 4 8 12 m.(s.(0)) m.(s.(1));
        g 1 5 9 13 m.(s.(2)) m.(s.(3));
        g 2 6 10 14 m.(s.(4)) m.(s.(5));
        g 3 7 11 15 m.(s.(6)) m.(s.(7));
        g 0 5 10 15 m.(s.(8)) m.(s.(9));
        g 1 6 11 12 m.(s.(10)) m.(s.(11));
        g 2 7 8 13 m.(s.(12)) m.(s.(13));
        g 3 4 9 14 m.(s.(14)) m.(s.(15))
      done;
      for i = 0 to 7 do h.(i) <- Int64.logxor h.(i) (Int64.logxor v.(i) v.(i + 8)) done;
      if not last then loop (offset + 128)
    in
    loop 0;
    Int64.logxor (Int64.logxor h.(0) h.(1)) (Int64.logxor h.(2) h.(3))

  let make_buffer size =
    let buf = Bytes.create size in
    let state = ref 0x123456789abcdef0L in
    let i = ref 0 in
    while !i < size do
      state := Int64.add !state 0x9e3779b97f4a7c15L;
      let z = !state in
      let z = Int64.mul (Int64.logxor z (Int64.shift_right_logical z 30)) 0xbf58476d1ce4e5b9L in
      let z = Int64.mul (Int64.logxor z (Int64.shift_right_logical z 27)) 0x94d049bb133111ebL in
      let z = Int64.logxor z (Int64.shift_right_logical z 31) in
      Bytes.set_int64_le buf !i z;
      i := !i + 8
    done;
    buf

  let scalar_kernel rounds =
    let acc = ref Int64.min_int in
    let f = ref (-0.0) in
    for i = 0 to rounds - 1 do
      let sh = i land 63 in
      let a = Int64.add (Int64.mul !acc 6364136223846793005L) 1442695040888963407L in
      acc := Int64.logxor (Int64.logxor a (Int64.shift_right_logical a sh)) (Int64.shift_left a (63 - sh));
      let x = float_of_int ((i land 1023) - 512) *. 0.0009765625 in
      f := !f *. 0.5 +. (x *. x -. 0.125) *. 0.25
    done;
    let fi = if !f > 0.0 then 1L else if !f < 0.0 then 2L else 3L in
    Int64.logxor !acc fi

  let run_once buf hash_reps =
    let acc = ref 0L in
    for i = 0 to hash_reps - 1 do
      acc := Int64.logxor !acc (blake2b_xor_first buf (Int64.of_int i))
    done;
    Int64.logxor !acc (scalar_kernel 1000000)

  let main warmup runs hash_reps =
    let buf = make_buffer 1048576 in
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once buf hash_reps done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once buf hash_reps;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 02: GC Trees + Write Barriers ==================== *)
module B02 = struct
  type tree =
    | Leaf of int64
    | Node of tree * tree * int64

  type holder = {
    mutable tree : tree;
    mutable label : string;
    mutable rev : int64;
  }

  let rec make_tree depth seed =
    if depth <= 0 then Leaf seed
    else
      let l = make_tree (depth - 1) (Int64.add (Int64.mul seed 3L) 1L) in
      let r = make_tree (depth - 1) (Int64.add (Int64.mul seed 5L) 2L) in
      Node (l, r, Int64.logand (Int64.logxor seed (Int64.of_int depth)) 0xFFFFL)

  let rec check_tree = function
    | Leaf v -> v
    | Node (l, r, tag) -> Int64.add (Int64.sub (check_tree l) (check_tree r)) tag

  let run_once max_depth barrier_rounds =
    let stretch = make_tree (max_depth + 1) 7L in
    let acc = ref (check_tree stretch) in
    let long_lived = make_tree max_depth 13L in
    let depth = ref 4 in
    while !depth <= max_depth do
      let iters = 1 lsl (max_depth - !depth + 4) in
      let chk = ref 0L in
      for i = 0 to iters - 1 do
        chk := Int64.add !chk (check_tree (make_tree !depth (Int64.of_int i)))
      done;
      acc := Int64.add (Int64.mul !acc 31L) !chk;
      depth := !depth + 2
    done;
    let num_holders = 2048 in
    let holders = Array.init num_holders (fun i ->
      { tree = make_tree 3 (Int64.of_int i); label = "h_" ^ string_of_int i; rev = 0L }
    ) in
    for p = 0 to 15 do ignore (check_tree (make_tree 11 (Int64.of_int p))) done;
    for r = 0 to barrier_rounds - 1 do
      let pref = "r" ^ string_of_int r ^ "_k" in
      for k = 0 to 127 do
        let idx = (r * 37 + k * 17) land (num_holders - 1) in
        let h = holders.(idx) in
        h.tree <- make_tree 4 (Int64.of_int (r * 1000 + k));
        h.label <- pref ^ string_of_int k;
        h.rev <- Int64.add h.rev 1L
      done
    done;
    let h_acc = ref (check_tree long_lived) in
    for i = 0 to num_holders - 1 do
      let h = holders.(i) in
      h_acc := Int64.add (Int64.add (Int64.add (Int64.mul !h_acc 33L) (check_tree h.tree))
                 (Int64.of_int (String.length h.label))) h.rev
    done;
    Int64.logxor !acc !h_acc

  let main warmup runs max_depth barrier_rounds =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once max_depth barrier_rounds done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once max_depth barrier_rounds;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 03: JSON AST + UTF-8 + Mutual Recursion ==================== *)
module B03 = struct
  type json =
    | JNull
    | JBool of bool
    | JInt of int64
    | JStr of string
    | JArr of json list
    | JObj of (string * json) list

  type parser = { src : string; len : int; mutable pos : int }

  let skip_ws p =
    while p.pos < p.len && (let c = p.src.[p.pos] in c = ' ' || c = '\t' || c = '\n' || c = '\r') do
      p.pos <- p.pos + 1
    done

  let parse_str p =
    p.pos <- p.pos + 1;
    let buf = Buffer.create 32 in
    let rec loop () =
      if p.pos < p.len then
        let c = p.src.[p.pos] in
        if c = '"' then p.pos <- p.pos + 1
        else if c = '\\' then begin
          p.pos <- p.pos + 1;
          let e = p.src.[p.pos] in
          p.pos <- p.pos + 1;
          Buffer.add_char buf (match e with 'n' -> '\n' | 't' -> '\t' | 'r' -> '\r' | _ -> e);
          loop ()
        end else begin
          Buffer.add_char buf c;
          p.pos <- p.pos + 1;
          loop ()
        end
    in
    loop ();
    Buffer.contents buf

  let parse_int p =
    let neg = p.pos < p.len && p.src.[p.pos] = '-' in
    if neg then p.pos <- p.pos + 1;
    let n = ref 0L in
    while p.pos < p.len && p.src.[p.pos] >= '0' && p.src.[p.pos] <= '9' do
      n := Int64.add (Int64.mul !n 10L) (Int64.of_int (Char.code p.src.[p.pos] - 48));
      p.pos <- p.pos + 1
    done;
    if neg then Int64.neg !n else !n

  let rec parse_value p =
    skip_ws p;
    match p.src.[p.pos] with
    | '"' -> JStr (parse_str p)
    | '[' ->
      p.pos <- p.pos + 1; skip_ws p;
      if p.pos < p.len && p.src.[p.pos] = ']' then (p.pos <- p.pos + 1; JArr [])
      else
        let rec loop acc =
          let v = parse_value p in
          skip_ws p;
          if p.src.[p.pos] = ',' then (p.pos <- p.pos + 1; loop (v :: acc))
          else (p.pos <- p.pos + 1; JArr (List.rev (v :: acc)))
        in
        loop []
    | '{' ->
      p.pos <- p.pos + 1; skip_ws p;
      if p.pos < p.len && p.src.[p.pos] = '}' then (p.pos <- p.pos + 1; JObj [])
      else
        let rec upsert k v = function
          | [] -> [(k, v)]
          | (ek, _) :: tl when ek = k -> (k, v) :: tl
          | hd :: tl -> hd :: upsert k v tl
        in
        let rec loop acc =
          skip_ws p;
          let k = parse_str p in
          skip_ws p; p.pos <- p.pos + 1;
          let v = parse_value p in
          let acc = upsert k v acc in
          skip_ws p;
          if p.src.[p.pos] = ',' then (p.pos <- p.pos + 1; loop acc)
          else (p.pos <- p.pos + 1; JObj acc)
        in
        loop []
    | 't' -> p.pos <- p.pos + 4; JBool true
    | 'f' -> p.pos <- p.pos + 5; JBool false
    | 'n' -> p.pos <- p.pos + 4; JNull
    | _ -> JInt (parse_int p)

  let rec transform depth = function
    | JNull -> JNull
    | JBool b -> JBool (not b)
    | JInt n -> JInt (Int64.add (Int64.mul n 3L) depth)
    | JStr s -> JStr s
    | JArr xs -> JArr (List.map (transform (Int64.add depth 1L)) xs)
    | JObj fs -> JObj (List.map (fun (k, v) -> (k, transform (Int64.add depth 1L) v)) fs)

  let write_escaped buf s =
    Buffer.add_char buf '"';
    for i = 0 to String.length s - 1 do
      match s.[i] with
      | '"' -> Buffer.add_string buf "\\\""
      | '\\' -> Buffer.add_string buf "\\\\"
      | '\n' -> Buffer.add_string buf "\\n"
      | c -> Buffer.add_char buf c
    done;
    Buffer.add_char buf '"'

  let rec write_json buf = function
    | JNull -> Buffer.add_string buf "null"
    | JBool true -> Buffer.add_string buf "true"
    | JBool false -> Buffer.add_string buf "false"
    | JInt n -> Buffer.add_string buf (Int64.to_string n)
    | JStr s -> write_escaped buf s
    | JArr xs ->
      Buffer.add_char buf '[';
      List.iteri (fun i v -> if i > 0 then Buffer.add_char buf ','; write_json buf v) xs;
      Buffer.add_char buf ']'
    | JObj fs ->
      Buffer.add_char buf '{';
      List.iteri (fun i (k, v) ->
        if i > 0 then Buffer.add_char buf ',';
        write_escaped buf k; Buffer.add_char buf ':'; write_json buf v
      ) fs;
      Buffer.add_char buf '}'

  let count_utf8_runes s =
    let c = ref 0L in
    for i = 0 to String.length s - 1 do
      if (Char.code s.[i] land 0xC0) <> 0x80 then c := Int64.add !c 1L
    done;
    !c

  let rec count_runes_and_tags tags = function
    | JNull -> 1L
    | JBool true -> 2L
    | JBool false -> 3L
    | JInt n -> Int64.logand n 255L
    | JStr s -> Hashtbl.replace tags s (); count_utf8_runes s
    | JArr xs -> List.fold_left (fun a v -> Int64.add a (count_runes_and_tags tags v)) 0L xs
    | JObj fs -> List.fold_left (fun a (k, v) ->
        Int64.add (Int64.add a (count_utf8_runes k)) (count_runes_and_tags tags v)
      ) 0L fs

  let fnv1a s =
    let h = ref 0xcbf29ce484222325L in
    for i = 0 to String.length s - 1 do
      h := Int64.mul (Int64.logxor !h (Int64.of_int (Char.code s.[i]))) 1099511628211L
    done;
    !h

  (* Native tail-call mutual recursion in OCaml! *)
  let rec mutual_a n acc =
    if n = 0 then acc else mutual_b (n - 1) (Int64.add acc (Int64.mul (Int64.of_int n) 7L))
  and mutual_b n acc =
    if n = 0 then acc else mutual_a (n - 1) (Int64.logxor acc (Int64.mul (Int64.of_int n) 13L))

  let build_fixture n_items =
    let b = Buffer.create (n_items * 140) in
    Buffer.add_string b "{\"records\":[";
    for i = 0 to n_items - 1 do
      if i > 0 then Buffer.add_char b ',';
      let tag = match i mod 4 with
        | 0 -> Printf.sprintf "alpha_\xe9\x9b\xaa_%d" (i mod 16)
        | 1 -> Printf.sprintf "beta_\xf0\x9f\x9a\x80_%d" (i mod 16)
        | 2 -> Printf.sprintf "gamma_\xce\xb1\xce\xb2_%d" (i mod 16)
        | _ -> Printf.sprintf "delta\\nquote\\\"_%d" (i mod 16)
      in
      Printf.bprintf b "{\"id\":%d,\"name\":\"%s\",\"active\":%s,\"meta\":{\"score\":%d,\"nil\":null,\"nums\":[%d,%d,%d]}}"
        i tag (if i mod 2 = 0 then "true" else "false") (i * 17 - 500) i (i + 1) (i * 2)
    done;
    Buffer.add_string b "]}";
    Buffer.contents b

  let run_once src reps =
    let acc = ref 0L in
    let ser = Buffer.create (String.length src) in
    for _ = 1 to reps do
      let ast = parse_value { src; len = String.length src; pos = 0 } in
      let ast2 = transform 1L ast in
      let tags = Hashtbl.create 64 in
      let rcount = count_runes_and_tags tags ast2 in
      Buffer.clear ser;
      write_json ser ast2;
      let h = fnv1a (Buffer.contents ser) in
      acc := Int64.add (Int64.add (Int64.add (Int64.mul !acc 31L) h) rcount) (Int64.of_int (Hashtbl.length tags))
    done;
    Int64.logxor !acc (mutual_a 10000 17L)

  let main warmup runs reps =
    let src = build_fixture 250 in
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once src reps done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once src reps;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 04: OCaml 5 Domains + Bounded Channel ==================== *)
module B04 = struct
  let mix64 x =
    let z = Int64.add x 0x9e3779b97f4a7c15L in
    let z = Int64.mul (Int64.logxor z (Int64.shift_right_logical z 30)) 0xbf58476d1ce4e5b9L in
    let z = Int64.mul (Int64.logxor z (Int64.shift_right_logical z 27)) 0x94d049bb133111ebL in
    Int64.logxor z (Int64.shift_right_logical z 31)

  type chan = {
    mu : Mutex.t;
    not_empty : Condition.t;
    not_full : Condition.t;
    q : int64 Queue.t;
    cap : int;
    mutable closed : bool;
  }

  let make_chan cap = {
    mu = Mutex.create ();
    not_empty = Condition.create ();
    not_full = Condition.create ();
    q = Queue.create ();
    cap;
    closed = false;
  }

  let send ch v =
    Mutex.lock ch.mu;
    while Queue.length ch.q >= ch.cap do Condition.wait ch.not_full ch.mu done;
    Queue.push v ch.q;
    Condition.signal ch.not_empty;
    Mutex.unlock ch.mu

  let close ch =
    Mutex.lock ch.mu;
    ch.closed <- true;
    Condition.broadcast ch.not_empty;
    Mutex.unlock ch.mu

  let recv ch =
    Mutex.lock ch.mu;
    while Queue.is_empty ch.q && not ch.closed do Condition.wait ch.not_empty ch.mu done;
    let res =
      if Queue.is_empty ch.q then None
      else begin
        let v = Queue.pop ch.q in
        Condition.signal ch.not_full;
        Some v
      end
    in
    Mutex.unlock ch.mu;
    res

  let run_once msgs_per_prod cancel_waves =
    let ch = make_chan 64 in
    let mu = Mutex.create () in
    let total_count = ref 0L in
    let done_prods = Atomic.make 0 in
    let cancelled = Atomic.make 0 in
    let prods = Array.init 4 (fun pid ->
      Domain.spawn (fun () ->
        for i = 0 to msgs_per_prod - 1 do
          send ch (mix64 (Int64.of_int (pid * 1000000 + i)))
        done;
        if Atomic.fetch_and_add done_prods 1 + 1 = 4 then close ch
      )
    ) in
    let cons = Array.init 4 (fun _ ->
      Domain.spawn (fun () ->
        let lx = ref 0L in
        let lc = ref 0 in
        let rec loop () =
          match recv ch with
          | None -> ()
          | Some v ->
            lx := Int64.logxor !lx v;
            incr lc;
            if (!lc land 15) = 0 then begin
              Mutex.lock mu; total_count := Int64.add !total_count 16L; Mutex.unlock mu
            end;
            loop ()
        in
        loop ();
        let rem = !lc land 15 in
        if rem > 0 then begin
          Mutex.lock mu; total_count := Int64.add !total_count (Int64.of_int rem); Mutex.unlock mu
        end;
        !lx
      )
    ) in
    Array.iter Domain.join prods;
    let total_xor = Array.fold_left (fun acc d -> Int64.logxor acc (Domain.join d)) 0L cons in
    for _ = 1 to cancel_waves do
      let gate = make_chan 1 in
      let d1 = Domain.spawn (fun () -> Fun.protect ~finally:(fun () -> ignore (Atomic.fetch_and_add cancelled 1)) (fun () -> ignore (recv gate))) in
      let d2 = Domain.spawn (fun () -> Fun.protect ~finally:(fun () -> ignore (Atomic.fetch_and_add cancelled 1)) (fun () -> ignore (recv gate))) in
      close gate;
      Domain.join d1;
      Domain.join d2
    done;
    Int64.logxor (Int64.logxor total_xor (mix64 !total_count)) (mix64 (Int64.mul (Int64.of_int (Atomic.get cancelled)) 997L))

  let main warmup runs msgs cancel_waves =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once msgs cancel_waves done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once msgs cancel_waves;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 05: N-Body Float64 ==================== *)
module B05 = struct
  let solar_mass = 39.47841760435743
  let days_per_year = 365.24

  type body = {
    mutable x: float; mutable y: float; mutable z: float;
    mutable vx: float; mutable vy: float; mutable vz: float;
    mass: float;
  }

  let sqrt_nr x =
    let g = ref (if x > 1.0 then x *. 0.5 else 1.0) in
    for _ = 1 to 12 do g := 0.5 *. (!g +. x /. !g) done;
    !g

  let make_bodies () =
    let b = [|
      { x = 0.0; y = 0.0; z = 0.0; vx = 0.0; vy = 0.0; vz = 0.0; mass = solar_mass };
      { x = 4.84143144246472090e+00; y = -1.16032004402742839e+00; z = -1.03622044471123109e-01;
        vx = 1.66007664274403694e-03 *. days_per_year; vy = 7.69901118419740425e-03 *. days_per_year; vz = -6.90460016972063023e-05 *. days_per_year;
        mass = 9.54791938424326609e-04 *. solar_mass };
      { x = 8.34336671824457987e+00; y = 4.12479856412430479e+00; z = -4.03523417114321381e-01;
        vx = -2.76742510726862411e-03 *. days_per_year; vy = 4.99852801234917238e-03 *. days_per_year; vz = 2.30417297573763929e-05 *. days_per_year;
        mass = 2.85885980666130812e-04 *. solar_mass };
      { x = 1.28943695621391310e+01; y = -1.51111514016986312e+01; z = -2.23307578892655734e-01;
        vx = 2.96460137564761618e-03 *. days_per_year; vy = 2.37847173959480950e-03 *. days_per_year; vz = -2.96589568540237556e-05 *. days_per_year;
        mass = 4.36624404335156298e-05 *. solar_mass };
      { x = 1.53796971148509165e+01; y = -2.59193146099879641e+01; z = 1.79258772950371181e-01;
        vx = 2.68067772490389322e-03 *. days_per_year; vy = 1.62824170038242295e-03 *. days_per_year; vz = -9.51592254519715870e-05 *. days_per_year;
        mass = 5.15138902046611451e-05 *. solar_mass };
    |] in
    let px = ref 0.0 and py = ref 0.0 and pz = ref 0.0 in
    for i = 0 to 4 do
      let m = b.(i).mass in
      let mvx = b.(i).vx *. m in
      let mvy = b.(i).vy *. m in
      let mvz = b.(i).vz *. m in
      px := !px +. mvx;
      py := !py +. mvy;
      pz := !pz +. mvz
    done;
    b.(0).vx <- -. !px /. solar_mass;
    b.(0).vy <- -. !py /. solar_mass;
    b.(0).vz <- -. !pz /. solar_mass;
    b

  let energy b =
    let e = ref 0.0 in
    for i = 0 to 4 do
      let bi = b.(i) in
      let vx2 = bi.vx *. bi.vx in
      let vy2 = bi.vy *. bi.vy in
      let vz2 = bi.vz *. bi.vz in
      let ke = (0.5 *. bi.mass) *. (vx2 +. vy2 +. vz2) in
      e := !e +. ke;
      for j = i + 1 to 4 do
        let bj = b.(j) in
        let dx = bi.x -. bj.x and dy = bi.y -. bj.y and dz = bi.z -. bj.z in
        let dx2 = dx *. dx in
        let dy2 = dy *. dy in
        let dz2 = dz *. dz in
        let dist = sqrt_nr (dx2 +. dy2 +. dz2) in
        let pe = (bi.mass *. bj.mass) /. dist in
        e := !e -. pe
      done
    done;
    !e

  let advance b dt =
    for i = 0 to 4 do
      let bi = b.(i) in
      for j = i + 1 to 4 do
        let bj = b.(j) in
        let dx = bi.x -. bj.x and dy = bi.y -. bj.y and dz = bi.z -. bj.z in
        let dx2 = dx *. dx in
        let dy2 = dy *. dy in
        let dz2 = dz *. dz in
        let dsq = dx2 +. dy2 +. dz2 in
        let dist = sqrt_nr dsq in
        let mag = dt /. (dsq *. dist) in
        let mj = bj.mass *. mag and mi = bi.mass *. mag in
        let dx_mj = dx *. mj and dy_mj = dy *. mj and dz_mj = dz *. mj in
        let dx_mi = dx *. mi and dy_mi = dy *. mi and dz_mi = dz *. mi in
        bi.vx <- bi.vx -. dx_mj; bi.vy <- bi.vy -. dy_mj; bi.vz <- bi.vz -. dz_mj;
        bj.vx <- bj.vx +. dx_mi; bj.vy <- bj.vy +. dy_mi; bj.vz <- bj.vz +. dz_mi
      done
    done;
    for k = 0 to 4 do
      let bk = b.(k) in
      let dtx = dt *. bk.vx and dty = dt *. bk.vy and dtz = dt *. bk.vz in
      bk.x <- bk.x +. dtx; bk.y <- bk.y +. dty; bk.z <- bk.z +. dtz
    done

  let run_once steps =
    let b = make_bodies () in
    let e0 = energy b in
    for _ = 1 to steps do advance b 0.01 done;
    let e1 = energy b in
    Int64.logxor (Int64.logxor (Int64.bits_of_float e0) (Int64.bits_of_float e1)) (Int64.bits_of_float b.(1).x)

  let main warmup runs steps =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once steps done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once steps;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 06: Fannkuch-Redux ==================== *)
module B06 = struct
  let fannkuch n =
    let p = Array.init n (fun i -> i) in
    let q = Array.init n (fun i -> i) in
    let s = Array.init n (fun i -> i) in
    let sign = ref 1 and max_flips = ref 0 and sum = ref 0 and done_f = ref false in
    while not !done_f do
      let q0 = ref p.(0) in
      if !q0 <> 0 then begin
        for k = 1 to n - 1 do q.(k) <- p.(k) done;
        let flips = ref 1 and counting = ref true in
        while !counting do
          let qq = q.(!q0) in
          if qq = 0 then begin
            sum := !sum + !sign * !flips;
            if !flips > !max_flips then max_flips := !flips;
            counting := false
          end else begin
            q.(!q0) <- !q0;
            if !q0 >= 3 then begin
              let lo = ref 1 and hi = ref (!q0 - 1) in
              while !lo < !hi do
                let t = q.(!lo) in q.(!lo) <- q.(!hi); q.(!hi) <- t;
                incr lo; decr hi
              done
            end;
            q0 := qq;
            incr flips
          end
        done
      end;
      if !sign = 1 then begin
        let t = p.(1) in p.(1) <- p.(0); p.(0) <- t;
        sign := -1
      end else begin
        let t = p.(1) in p.(1) <- p.(2); p.(2) <- t;
        sign := 1;
        let idx = ref 2 and stepped = ref false in
        while !idx < n && not !stepped do
          let sx = s.(!idx) in
          if sx <> 0 then begin s.(!idx) <- sx - 1; stepped := true end
          else if !idx = n - 1 then begin done_f := true; stepped := true end
          else begin
            s.(!idx) <- !idx;
            let t0 = p.(0) in
            for m = 0 to !idx do p.(m) <- p.(m + 1) done;
            p.(!idx + 1) <- t0;
            incr idx
          end
        done
      end
    done;
    let lo = Int64.logand (Int64.of_int !sum) 0xFFFFFFFFL in
    let hi = Int64.shift_left (Int64.logand (Int64.of_int !max_flips) 0xFFFFFFFFL) 32 in
    Int64.logor lo hi

  let main warmup runs n =
    let last = ref 0L in
    for _ = 1 to warmup do last := fannkuch n done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := fannkuch n;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 07: Sieve + MergeSort + Min-Heap Dijkstra ==================== *)
module B07 = struct
  let fnv_offset = -3750763034362895579L
  let fnv_prime = 1099511628211L
  let fnv_mix h v = Int64.mul (Int64.logxor h v) fnv_prime
  let xorshift64 s =
    let s = Int64.logxor s (Int64.shift_left s 13) in
    let s = Int64.logxor s (Int64.shift_right_logical s 7) in
    Int64.logxor s (Int64.shift_left s 17)

  let run_sieve limit =
    let is_comp = Bytes.make (limit + 1) '\000' in
    let p = ref 2 in
    while !p * !p <= limit do
      if Bytes.get is_comp !p = '\000' then begin
        let m = ref (!p * !p) in
        while !m <= limit do Bytes.set is_comp !m '\001'; m := !m + !p done
      end;
      incr p
    done;
    let h = ref fnv_offset and cnt = ref 0 in
    for k = 2 to limit do
      if Bytes.get is_comp k = '\000' then begin incr cnt; h := fnv_mix !h (Int64.of_int k) end
    done;
    fnv_mix !h (Int64.of_int !cnt)

  let run_mergesort n =
    let a = Array.make n 0L and b = Array.make n 0L in
    let st = ref 0x123456789ABCDEFL in
    for i = 0 to n - 1 do
      st := xorshift64 !st;
      a.(i) <- Int64.logand !st 0x7FFFFFFFL
    done;
    let width = ref 1 in
    while !width < n do
      let left = ref 0 in
      while !left < n do
        let mid = min (!left + !width) n in
        let right = min (!left + !width * 2) n in
        let p = ref !left and q = ref mid and dst = ref !left in
        while !p < mid && !q < right do
          if a.(!p) <= a.(!q) then begin b.(!dst) <- a.(!p); incr p end
          else begin b.(!dst) <- a.(!q); incr q end;
          incr dst
        done;
        while !p < mid do b.(!dst) <- a.(!p); incr p; incr dst done;
        while !q < right do b.(!dst) <- a.(!q); incr q; incr dst done;
        Array.blit b !left a !left (right - !left);
        left := !left + !width * 2
      done;
      width := !width * 2
    done;
    let h = ref fnv_offset in
    for j = 0 to n - 1 do
      if j > 0 && a.(j - 1) > a.(j) then failwith "sort";
      if (j land 63) = 0 then h := fnv_mix !h a.(j)
    done;
    fnv_mix !h a.(n - 1)

  type min_heap = { mutable hk: int64 array; mutable hv: int array; mutable len: int }

  let heap_push hp key v =
    if hp.len = Array.length hp.hk then begin
      let nc = Array.length hp.hk * 2 in
      let nk = Array.make nc 0L and nv = Array.make nc 0 in
      Array.blit hp.hk 0 nk 0 hp.len; Array.blit hp.hv 0 nv 0 hp.len;
      hp.hk <- nk; hp.hv <- nv
    end;
    let idx = ref hp.len in
    hp.len <- hp.len + 1;
    hp.hk.(!idx) <- key; hp.hv.(!idx) <- v;
    while !idx > 0 do
      let par = (!idx - 1) lsr 1 in
      if hp.hk.(par) <= hp.hk.(!idx) then idx := 0
      else begin
        let tk = hp.hk.(par) in hp.hk.(par) <- hp.hk.(!idx); hp.hk.(!idx) <- tk;
        let tv = hp.hv.(par) in hp.hv.(par) <- hp.hv.(!idx); hp.hv.(!idx) <- tv;
        idx := par
      end
    done

  let heap_pop hp =
    let tk = hp.hk.(0) and tv = hp.hv.(0) in
    let n = hp.len - 1 in
    hp.len <- n;
    if n > 0 then begin
      hp.hk.(0) <- hp.hk.(n); hp.hv.(0) <- hp.hv.(n);
      let idx = ref 0 and go = ref true in
      while !go do
        let l = !idx * 2 + 1 in
        if l >= n then go := false
        else begin
          let r = l + 1 in
          let best = if r < n && hp.hk.(r) < hp.hk.(l) then r else l in
          if hp.hk.(!idx) <= hp.hk.(best) then go := false
          else begin
            let k = hp.hk.(!idx) in hp.hk.(!idx) <- hp.hk.(best); hp.hk.(best) <- k;
            let v = hp.hv.(!idx) in hp.hv.(!idx) <- hp.hv.(best); hp.hv.(best) <- v;
            idx := best
          end
        end
      done
    end;
    (tk, tv)

  let run_dijkstra v_count =
    let deg = 6 in
    let to_arr = Array.make (v_count * deg) 0 in
    let wt_arr = Array.make (v_count * deg) 0L in
    let st = ref 0x517CC1B727220A95L in
    for u = 0 to v_count - 1 do
      for e = 0 to deg - 1 do
        st := xorshift64 !st;
        to_arr.(u * deg + e) <- Int64.to_int (Int64.rem (Int64.logand !st 0x7FFFFFFFL) (Int64.of_int v_count));
        st := xorshift64 !st;
        wt_arr.(u * deg + e) <- Int64.add (Int64.rem (Int64.logand !st 0x7FFFFFFFL) 997L) 1L
      done
    done;
    let inf = 1_000_000_000_000L in
    let dist = Array.make v_count inf in
    let hp = { hk = Array.make 1024 0L; hv = Array.make 1024 0; len = 0 } in
    let h = ref fnv_offset in
    for s_idx = 0 to 3 do
      let src = (s_idx * (v_count / 4)) mod v_count in
      Array.fill dist 0 v_count inf;
      dist.(src) <- 0L; hp.len <- 0; heap_push hp 0L src;
      while hp.len > 0 do
        let (d, cur) = heap_pop hp in
        if d <= dist.(cur) then begin
          let base = cur * deg in
          for e = 0 to deg - 1 do
            let nxt = to_arr.(base + e) in
            let nd = Int64.add d wt_arr.(base + e) in
            if nd < dist.(nxt) then begin dist.(nxt) <- nd; heap_push hp nd nxt end
          done
        end
      done;
      for k = 0 to v_count - 1 do
        if dist.(k) < inf then h := fnv_mix !h dist.(k)
      done
    done;
    !h

  let run_once () =
    Int64.logxor (Int64.logxor (run_sieve 200000) (run_mergesort 65536)) (run_dijkstra 2048)

  let main warmup runs =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once () done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once ();
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 08: CPU Parallel + 64-bit Kernel ==================== *)
module B08 = struct
  let sm x =
    let z = Int64.add x 0x9e3779b97f4a7c15L in
    let z = Int64.mul (Int64.logxor z (Int64.shift_right_logical z 30)) 0xbf58476d1ce4e5b9L in
    let z = Int64.mul (Int64.logxor z (Int64.shift_right_logical z 27)) 0x94d049bb133111ebL in
    Int64.logxor z (Int64.shift_right_logical z 31)

  let ck c rounds =
    simd_ck (Int64.of_int c) (Int64.of_int rounds)

  let ck_scalar c =
    let ci = Int64.of_int c in
    let a = ref (sm (Int64.add (Int64.mul ci 2L) 1L)) in
    let b = ref (sm (Int64.add (Int64.mul ci 2L) 2L)) in
    let x = ref (0.5 +. float_of_int (c mod 17) *. 0.125) in
    let y = ref (1.0 +. float_of_int (c mod 13) *. 0.25) in
    for r = 0 to 255 do
      let ri = Int64.of_int r in
      a := Int64.logxor (Int64.add !a 0x9e3779b97f4a7c15L) ri;
      b := Int64.logxor (Int64.add !b 0x517cc1b727220a95L) (Int64.add (Int64.mul ri 3L) 1L);
      x := !x *. 1.0001220703125 +. 0.0078125;
      y := !y *. 0.9998779296875 -. 0.00390625
    done;
    sm (Int64.logxor
          (Int64.logxor (Int64.logxor !a !b) (Int64.bits_of_float !x))
          (Int64.logxor (Int64.bits_of_float !y) ci))

  let run_once n rounds =
    let workers = 4 in
    let ds = Array.init workers (fun k ->
      Domain.spawn (fun () ->
        let lo = n * k / workers in
        let hi = n * (k + 1) / workers in
        let acc = ref 0L in
        for c = lo to hi - 1 do
          acc := Int64.logxor !acc (ck c rounds)
        done;
        !acc
      )
    ) in
    Array.fold_left (fun acc d -> Int64.logxor acc (Domain.join d)) 0L ds

  let main warmup runs n rounds =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once n rounds done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once n rounds;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 09: Contended MPMC Channel + Mutex + Atomic ==================== *)
module B09 = struct
  let sm x = B08.sm x

  let run_once m =
    let cap = 256 in
    let buf = Array.make cap 0L in
    let head = ref 0 and tail = ref 0 and len = ref 0 and closed = ref false in
    let mu = Mutex.create () in
    let not_empty = Condition.create () in
    let not_full = Condition.create () in
    let ops = Atomic.make 0 in
    let acc_mu = Mutex.create () in
    let acc_x = ref 0L and acc_c = ref 0L in
    let prods = Array.init 4 (fun pid ->
      Domain.spawn (fun () ->
        let base = Int64.mul (Int64.of_int pid) 1000000L in
        for i = 0 to m - 1 do
          let v = sm (Int64.add base (Int64.of_int i)) in
          Mutex.lock mu;
          while !len = cap do Condition.wait not_full mu done;
          buf.(!tail) <- v;
          tail := (!tail + 1) land (cap - 1);
          incr len;
          Condition.signal not_empty;
          Mutex.unlock mu
        done
      )
    ) in
    let cons = Array.init 4 (fun _ ->
      Domain.spawn (fun () ->
        let bx = ref 0L and bc = ref 0 in
        let rec loop () =
          Mutex.lock mu;
          while !len = 0 && not !closed do Condition.wait not_empty mu done;
          if !len = 0 && !closed then begin
            Mutex.unlock mu
          end else begin
            let v = buf.(!head) in
            head := (!head + 1) land (cap - 1);
            decr len;
            Condition.signal not_full;
            Mutex.unlock mu;
            ignore (Atomic.fetch_and_add ops 1);
            bx := Int64.logxor !bx v;
            incr bc;
            if !bc = 4 then begin
              Mutex.lock acc_mu;
              acc_x := Int64.logxor !acc_x !bx;
              acc_c := Int64.add !acc_c 4L;
              Mutex.unlock acc_mu;
              bx := 0L; bc := 0
            end;
            loop ()
          end
        in
        loop ();
        if !bc > 0 then begin
          Mutex.lock acc_mu;
          acc_x := Int64.logxor !acc_x !bx;
          acc_c := Int64.add !acc_c (Int64.of_int !bc);
          Mutex.unlock acc_mu
        end
      )
    ) in
    Array.iter Domain.join prods;
    Mutex.lock mu;
    closed := true;
    Condition.broadcast not_empty;
    Mutex.unlock mu;
    Array.iter Domain.join cons;
    let wave = Atomic.make 0 in
    let waves = max 8 (m / 250) in
    let wx = ref 0L in
    for w = 0 to waves - 1 do
      let hs = Array.init 4 (fun t ->
        Domain.spawn (fun () ->
          for _ = 1 to 16 do ignore (Atomic.fetch_and_add wave 1) done;
          sm (Int64.of_int (w * 17 + t))
        )
      ) in
      Array.iter (fun h -> wx := Int64.logxor !wx (Domain.join h)) hs
    done;
    let ops_v = Int64.of_int (Atomic.get ops) in
    let wave_v = Int64.of_int (Atomic.get wave) in
    Int64.logxor
      (Int64.logxor !acc_x !wx)
      (Int64.logxor (sm ops_v) (sm (Int64.add (Int64.mul !acc_c 31L) wave_v)))

  let main warmup runs m =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once m done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once m;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 10: Loopback TCP Echo + Batch File I/O ==================== *)
module B10 = struct
  let sm x = B08.sm x

  let io_all fd buf len is_write =
    let off = ref 0 in
    while !off < len do
      let k =
        if is_write then Unix.write fd buf !off (len - !off)
        else Unix.read fd buf !off (len - !off)
      in
      if k <= 0 then failwith "socket eof";
      off := !off + k
    done

  let run_once conns reqs num_files =
    let srv = Unix.socket Unix.PF_INET Unix.SOCK_STREAM 0 in
    Unix.bind srv (Unix.ADDR_INET (Unix.inet_addr_loopback, 0));
    Unix.listen srv (max 64 conns);
    let port = match Unix.getsockname srv with Unix.ADDR_INET (_, p) -> p | _ -> failwith "addr" in
    let srv_t = Thread.create (fun () ->
      let hs = Array.init conns (fun _ ->
        let (s, _) = Unix.accept srv in
        Unix.setsockopt s Unix.TCP_NODELAY true;
        Thread.create (fun () ->
          let buf = Bytes.create 128 in
          for _ = 0 to reqs - 1 do
            io_all s buf 128 false;
            for w = 0 to 15 do
              let v = Int64.logxor (Bytes.get_int64_le buf (w * 8)) 0x5a5a5a5a5a5a5a5aL in
              Bytes.set_int64_le buf (w * 8) v
            done;
            io_all s buf 128 true
          done;
          Unix.close s
        ) ()
      ) in
      Array.iter Thread.join hs;
      Unix.close srv
    ) () in
    let res = Array.make conns 0L in
    let cs = Array.init conns (fun cid ->
      Thread.create (fun () ->
        let s = Unix.socket Unix.PF_INET Unix.SOCK_STREAM 0 in
        Unix.connect s (Unix.ADDR_INET (Unix.inet_addr_loopback, port));
        Unix.setsockopt s Unix.TCP_NODELAY true;
        let buf = Bytes.create 128 in
        let acc = ref 0L in
        for rid = 0 to reqs - 1 do
          for w = 0 to 15 do
            let x = Int64.logxor
              (Int64.logxor (Int64.shift_left (Int64.of_int cid) 20)
                            (Int64.shift_left (Int64.of_int rid) 4))
              (Int64.of_int w) in
            Bytes.set_int64_le buf (w * 8) (sm x)
          done;
          io_all s buf 128 true;
          io_all s buf 128 false;
          for w = 0 to 15 do
            acc := Int64.logxor !acc (Bytes.get_int64_le buf (w * 8))
          done
        done;
        Unix.close s;
        res.(cid) <- !acc
      ) ()
    ) in
    Array.iter Thread.join cs;
    Thread.join srv_t;
    let net_xor = Array.fold_left Int64.logxor 0L res in
    let dir = Printf.sprintf "keel_bench10_ml_%d" (Unix.getpid ()) in
    Unix.mkdir dir 0o755;
    let page = Bytes.create 4096 in
    for f = 0 to num_files - 1 do
      for w = 0 to 511 do
        let x = Int64.logxor
          (Int64.logxor (Int64.shift_left (Int64.of_int f) 16) (Int64.of_int w))
          0x1234L in
        Bytes.set_int64_le page (w * 8) (sm x)
      done;
      let oc = open_out_bin (Printf.sprintf "%s/f_%d.bin" dir f) in
      output_bytes oc page;
      close_out oc
    done;
    let fs_xor = ref 0L in
    for f = 0 to num_files - 1 do
      let p = Printf.sprintf "%s/f_%d.bin" dir f in
      let ic = open_in_bin p in
      really_input ic page 0 4096;
      close_in ic;
      for w = 0 to 511 do
        fs_xor := Int64.logxor !fs_xor (sm (Bytes.get_int64_le page (w * 8)))
      done;
      Sys.remove p
    done;
    Unix.rmdir dir;
    let tag = Int64.add
      (Int64.add (Int64.mul (Int64.of_int conns) 1000003L) (Int64.mul (Int64.of_int reqs) 1009L))
      (Int64.of_int num_files) in
    Int64.logxor (Int64.logxor net_xor !fs_xor) (sm tag)

  let main warmup runs conns reqs num_files =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once conns reqs num_files done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once conns reqs num_files;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

(* ==================== 11: Multiplexed TCP + Timers + Channel Fan-In ==================== *)
module B11 = struct
  let sm x = B08.sm x

  let run_once num_tasks =
    let sock_tasks = max 1 (num_tasks / 4) in
    let timer_tasks = num_tasks - sock_tasks in
    let srv = Unix.socket Unix.PF_INET Unix.SOCK_STREAM 0 in
    Unix.bind srv (Unix.ADDR_INET (Unix.inet_addr_loopback, 0));
    Unix.listen srv (max 64 sock_tasks);
    let port = match Unix.getsockname srv with Unix.ADDR_INET (_, p) -> p | _ -> failwith "addr" in
    let q_mu = Mutex.create () in
    let q_cv = Condition.create () in
    let q = Queue.create () in
    let srv_t = Thread.create (fun () ->
      let hs = Array.init sock_tasks (fun _ ->
        let (s, _) = Unix.accept srv in
        Unix.setsockopt s Unix.TCP_NODELAY true;
        Thread.create (fun () ->
          let buf = Bytes.create 32 in
          for _ = 0 to 3 do
            B10.io_all s buf 32 false;
            for w = 0 to 3 do
              let v = Int64.logxor (Bytes.get_int64_le buf (w * 8)) 0xa5a5a5a5a5a5a5a5L in
              Bytes.set_int64_le buf (w * 8) v
            done;
            B10.io_all s buf 32 true
          done;
          Unix.close s
        ) ()
      ) in
      Array.iter Thread.join hs;
      Unix.close srv
    ) () in
    let sres = Array.make sock_tasks 0L in
    let cs = Array.init sock_tasks (fun cid ->
      Thread.create (fun () ->
        let s = Unix.socket Unix.PF_INET Unix.SOCK_STREAM 0 in
        Unix.connect s (Unix.ADDR_INET (Unix.inet_addr_loopback, port));
        Unix.setsockopt s Unix.TCP_NODELAY true;
        let buf = Bytes.create 32 in
        let acc = ref 0L in
        for rid = 0 to 3 do
          for w = 0 to 3 do
            let x = Int64.logxor
              (Int64.logxor (Int64.shift_left (Int64.of_int cid) 12)
                            (Int64.shift_left (Int64.of_int rid) 4))
              (Int64.logxor (Int64.of_int w) 0x77L) in
            Bytes.set_int64_le buf (w * 8) (sm x)
          done;
          B10.io_all s buf 32 true;
          B10.io_all s buf 32 false;
          for w = 0 to 3 do
            acc := Int64.logxor !acc (Bytes.get_int64_le buf (w * 8))
          done
        done;
        Unix.close s;
        sres.(cid) <- !acc
      ) ()
    ) in
    let ts = Array.init timer_tasks (fun tid ->
      Thread.create (fun () ->
        if tid mod 16 = 0 then Unix.sleepf 0.001 else Thread.yield ();
        let v = sm (Int64.add (Int64.mul (Int64.of_int tid) 131L) 0x55L) in
        Mutex.lock q_mu;
        Queue.push v q;
        Condition.signal q_cv;
        Mutex.unlock q_mu
      ) ()
    ) in
    Array.iter Thread.join cs;
    Array.iter Thread.join ts;
    Thread.join srv_t;
    let sock_xor = Array.fold_left Int64.logxor 0L sres in
    let timer_xor = ref 0L in
    Mutex.lock q_mu;
    for _ = 1 to timer_tasks do
      while Queue.is_empty q do Condition.wait q_cv q_mu done;
      timer_xor := Int64.logxor !timer_xor (Queue.pop q)
    done;
    Mutex.unlock q_mu;
    Int64.logxor (Int64.logxor sock_xor !timer_xor)
      (sm (Int64.add (Int64.mul (Int64.of_int num_tasks) 7919L) 17L))

  let main warmup runs num_tasks =
    let last = ref 0L in
    for _ = 1 to warmup do last := run_once num_tasks done;
    for _ = 1 to runs do
      let t0 = monotonic_ns () in
      last := run_once num_tasks;
      let dt = Int64.to_float (Int64.sub (monotonic_ns ()) t0) /. 1e6 in
      Printf.printf "RUN_MS=%.6f\n%!" dt
    done;
    Printf.printf "CHECKSUM=%016Lx\n%!" !last
end

let arg_int idx def =
  if Array.length Sys.argv > idx then int_of_string Sys.argv.(idx) else def

let () =
  if Array.length Sys.argv < 2 then (prerr_endline "Usage: bench <01..11> ..."; exit 1);
  match Sys.argv.(1) with
  | "01" -> B01.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 4)
  | "02" -> B02.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 14) (arg_int 5 120)
  | "03" -> B03.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 10)
  | "04" -> B04.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 5000) (arg_int 5 100)
  | "05" -> B05.main (arg_int 2 1) (arg_int 3 5) (arg_int 4 100000)
  | "06" -> B06.main (arg_int 2 1) (arg_int 3 5) (arg_int 4 9)
  | "07" -> B07.main (arg_int 2 1) (arg_int 3 5)
  | "08" -> B08.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 4096) (arg_int 5 256)
  | "09" -> B09.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 25000)
  | "10" -> B10.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 16) (arg_int 5 256) (arg_int 6 128)
  | "11" -> B11.main (arg_int 2 1) (arg_int 3 3) (arg_int 4 512)
  | s -> prerr_endline ("Unknown bench: " ^ s); exit 1
