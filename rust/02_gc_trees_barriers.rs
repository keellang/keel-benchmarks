#![allow(unexpected_cfgs)]
use std::env;
use std::time::Instant;

// Idiomatic Rust: arena-backed Vec<Node> for scoped trees + Box<Tree> for mutated holders
enum Tree {
    Leaf(u64),
    Node(Box<Tree>, Box<Tree>, u64),
}

struct ArenaNode {
    left: u32,
    right: u32,
    val: u64,
}

fn make_arena_tree(nodes: &mut Vec<ArenaNode>, depth: i32, seed: u64) -> u32 {
    if depth <= 0 {
        let idx = nodes.len() as u32;
        nodes.push(ArenaNode { left: u32::MAX, right: u32::MAX, val: seed });
        idx
    } else {
        let l = make_arena_tree(nodes, depth - 1, seed.wrapping_mul(3).wrapping_add(1));
        let r = make_arena_tree(nodes, depth - 1, seed.wrapping_mul(5).wrapping_add(2));
        let idx = nodes.len() as u32;
        nodes.push(ArenaNode { left: l, right: r, val: (seed ^ (depth as u64)) & 0xFFFF });
        idx
    }
}

fn check_arena_tree(nodes: &[ArenaNode], idx: u32) -> u64 {
    let n = &nodes[idx as usize];
    if n.left == u32::MAX {
        n.val
    } else {
        check_arena_tree(nodes, n.left)
            .wrapping_sub(check_arena_tree(nodes, n.right))
            .wrapping_add(n.val)
    }
}

fn make_box_tree(depth: i32, seed: u64) -> Box<Tree> {
    if depth <= 0 {
        Box::new(Tree::Leaf(seed))
    } else {
        let l = make_box_tree(depth - 1, seed.wrapping_mul(3).wrapping_add(1));
        let r = make_box_tree(depth - 1, seed.wrapping_mul(5).wrapping_add(2));
        Box::new(Tree::Node(l, r, (seed ^ (depth as u64)) & 0xFFFF))
    }
}

fn check_box_tree(t: &Tree) -> u64 {
    match t {
        Tree::Leaf(v) => *v,
        Tree::Node(l, r, tag) => check_box_tree(l).wrapping_sub(check_box_tree(r)).wrapping_add(*tag),
    }
}

struct Holder {
    tree: Box<Tree>,
    label: String,
    rev: u64,
}

fn run_once(max_depth: i32, barrier_rounds: usize) -> u64 {
    #[cfg(arena)]
    let mut stretch_nodes = Vec::with_capacity((1usize << (max_depth + 2)) - 1);
    #[cfg(arena)]
    let stretch_root = make_arena_tree(&mut stretch_nodes, max_depth + 1, 7);
    #[cfg(arena)]
    let mut acc = check_arena_tree(&stretch_nodes, stretch_root);
    #[cfg(arena)]
    drop(stretch_nodes);
    #[cfg(not(arena))]
    let mut acc = {
        let stretch = make_box_tree(max_depth + 1, 7);
        check_box_tree(&stretch)
    };

    #[cfg(arena)]
    let mut long_nodes = Vec::with_capacity((1usize << (max_depth + 1)) - 1);
    #[cfg(arena)]
    let long_root = make_arena_tree(&mut long_nodes, max_depth, 13);
    #[cfg(not(arena))]
    let long_lived = make_box_tree(max_depth, 13);

    let mut depth = 4;
        #[cfg(arena)]
        let mut scratch = Vec::new();
    while depth <= max_depth {
        let iters = 1usize << (max_depth - depth + 4);
        let mut chk = 0u64;
        for i in 0..iters {
            #[cfg(arena)]
            {
                scratch.clear();
                let root = make_arena_tree(&mut scratch, depth, i as u64);
                chk = chk.wrapping_add(check_arena_tree(&scratch, root));
            }
            #[cfg(not(arena))]
            {
                let tree = make_box_tree(depth, i as u64);
                chk = chk.wrapping_add(check_box_tree(&tree));
            }
        }
        acc = acc.wrapping_mul(31).wrapping_add(chk);
        depth += 2;
    }

    let num_holders = 2048usize;
    let mut holders: Vec<Holder> = (0..num_holders)
        .map(|i| Holder {
            tree: make_box_tree(3, i as u64),
            label: format!("h_{}", i),
            rev: 0,
        })
        .collect();

    for p in 0..16 {
        #[cfg(arena)]
        {
            scratch.clear();
            let root = make_arena_tree(&mut scratch, 11, p as u64);
            std::hint::black_box(check_arena_tree(&scratch, root));
        }
        #[cfg(not(arena))]
        {
            let tree = make_box_tree(11, p as u64);
            std::hint::black_box(check_box_tree(&tree));
        }
    }

    for r in 0..barrier_rounds {
        for k in 0..128 {
            let idx = (r * 37 + k * 17) & (num_holders - 1);
            let h = &mut holders[idx];
            h.tree = make_box_tree(4, (r * 1000 + k) as u64);
            h.label = format!("r{}_k{}", r, k);
            h.rev += 1;
        }
    }

    #[cfg(arena)]
    let mut h_acc = check_arena_tree(&long_nodes, long_root);
    #[cfg(not(arena))]
    let mut h_acc = check_box_tree(&long_lived);
    for h in &holders {
        h_acc = h_acc
            .wrapping_mul(33)
            .wrapping_add(check_box_tree(&h.tree))
            .wrapping_add(h.label.len() as u64)
            .wrapping_add(h.rev);
    }
    acc ^ h_acc
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let max_depth: i32 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(14);
    let barrier_rounds: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(120);
    let mut last = 0u64;
    for _ in 0..warmup {
        last = run_once(max_depth, barrier_rounds);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        last = run_once(max_depth, barrier_rounds);
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }
    println!("CHECKSUM={:016x}", last);
}
