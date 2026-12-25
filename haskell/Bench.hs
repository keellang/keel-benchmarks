{-# LANGUAGE BangPatterns #-}
{-# LANGUAGE OverloadedStrings #-}
module Main where

import Control.Concurrent
import Control.Exception (evaluate, finally, mask_)
import Control.Monad (forM_, replicateM_, when)
import Data.Array.IO (IOArray, IOUArray, newArray, readArray, writeArray)
import Data.Array.Unboxed (UArray, listArray, (!))
import Data.Bits
import qualified Data.ByteString as BS
import qualified Data.ByteString.Builder as BSB
import qualified Data.ByteString.Lazy as BSL
import Data.Char (ord)
import Control.Concurrent.STM
import Data.Int (Int32, Int64)
import Data.IORef
import Data.List (foldl')
import qualified Data.Set as Set
import Data.Word (Word8, Word32, Word64)
import Foreign.C.Types (CInt(..))
import Foreign.Marshal.Alloc (alloca, allocaBytes)
import Foreign.Ptr (Ptr)
import Foreign.Storable (peek, peekByteOff, pokeByteOff)
import GHC.Clock (getMonotonicTimeNSec)
import GHC.Float (castDoubleToWord64)
import System.Directory (createDirectoryIfMissing, removeDirectory, removeFile)
import System.Environment (getArgs)
import Text.Printf (printf)

-- ==================== 01: Scalar & BLAKE2b ====================
iv0, iv1, iv2, iv3, iv4, iv5, iv6, iv7 :: Word64
iv0 = 0x6a09e667f3bcc908
iv1 = 0xbb67ae8584caa73b
iv2 = 0x3c6ef372fe94f82b
iv3 = 0xa54ff53a5f1d36f1
iv4 = 0x510e527fade682d1
iv5 = 0x9b05688c2b3e6c1f
iv6 = 0x1f83d9abfb41bd6b
iv7 = 0x5be0cd19137e2179

sigmaArr :: UArray Int Int
sigmaArr = listArray (0, 159)
  [  0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15
  , 14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3
  , 11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4
  ,  7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8
  ,  9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13
  ,  2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9
  , 12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11
  , 13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10
  ,  6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5
  , 10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0
  ]

{-# INLINE readU64LE #-}
readU64LE :: BS.ByteString -> Int -> Int -> Word64
readU64LE !bs !off !stop
  | off >= stop = 0
  | off + 8 <= stop =
      let b0 = fromIntegral (BS.index bs off) :: Word64
          b1 = fromIntegral (BS.index bs (off + 1)) :: Word64
          b2 = fromIntegral (BS.index bs (off + 2)) :: Word64
          b3 = fromIntegral (BS.index bs (off + 3)) :: Word64
          b4 = fromIntegral (BS.index bs (off + 4)) :: Word64
          b5 = fromIntegral (BS.index bs (off + 5)) :: Word64
          b6 = fromIntegral (BS.index bs (off + 6)) :: Word64
          b7 = fromIntegral (BS.index bs (off + 7)) :: Word64
      in b0 .|. (b1 `shiftL` 8) .|. (b2 `shiftL` 16) .|. (b3 `shiftL` 24)
            .|. (b4 `shiftL` 32) .|. (b5 `shiftL` 40) .|. (b6 `shiftL` 48) .|. (b7 `shiftL` 56)
  | otherwise = go off 0 0
  where
    go !i !sh !acc
      | i >= stop || sh >= 64 = acc
      | otherwise = go (i + 1) (sh + 8) (acc .|. (fromIntegral (BS.index bs i) `shiftL` sh))

blake2bXorFirst :: BS.ByteString -> Word64 -> IO Word64
blake2bXorFirst !bs !salt = do
  let !total = BS.length bs
  v <- newArray (0, 15) 0 :: IO (IOUArray Int Word64)
  m <- newArray (0, 15) 0 :: IO (IOUArray Int Word64)
  let go !offset !h0 !h1 !h2 !h3 !h4 !h5 !h6 !h7 = do
        let !lastBlk = total - offset <= 128
            !endPos = if lastBlk then total else offset + 128
            !flag = if lastBlk then complement 0 else 0
        forM_ [0..15] $ \i -> do
          let !w0 = readU64LE bs (offset + i * 8) endPos
              !w = if offset == 0 && i == 0 then w0 `xor` (salt .&. 255) else w0
          writeArray m i w
        writeArray v 0 h0; writeArray v 1 h1; writeArray v 2 h2; writeArray v 3 h3
        writeArray v 4 h4; writeArray v 5 h5; writeArray v 6 h6; writeArray v 7 h7
        writeArray v 8 iv0; writeArray v 9 iv1; writeArray v 10 iv2; writeArray v 11 iv3
        writeArray v 12 (iv4 `xor` fromIntegral endPos); writeArray v 13 iv5
        writeArray v 14 (iv6 `xor` flag); writeArray v 15 iv7
        let g !a !b !c !d !x !y = do
              va <- readArray v a; vb <- readArray v b; vc <- readArray v c; vd <- readArray v d
              let !va1 = va + vb + x
                  !vd1 = rotateR (vd `xor` va1) 32
                  !vc1 = vc + vd1
                  !vb1 = rotateR (vb `xor` vc1) 24
                  !va2 = va1 + vb1 + y
                  !vd2 = rotateR (vd1 `xor` va2) 16
                  !vc2 = vc1 + vd2
                  !vb2 = rotateR (vb1 `xor` vc2) 63
              writeArray v a va2; writeArray v b vb2; writeArray v c vc2; writeArray v d vd2
        forM_ [0..11] $ \r -> do
          let !base = (r `mod` 10) * 16
              mget k = readArray m (sigmaArr ! (base + k))
          m0 <- mget 0; m1 <- mget 1; g 0 4 8 12 m0 m1
          m2 <- mget 2; m3 <- mget 3; g 1 5 9 13 m2 m3
          m4 <- mget 4; m5 <- mget 5; g 2 6 10 14 m4 m5
          m6 <- mget 6; m7 <- mget 7; g 3 7 11 15 m6 m7
          m8 <- mget 8; m9 <- mget 9; g 0 5 10 15 m8 m9
          m10 <- mget 10; m11 <- mget 11; g 1 6 11 12 m10 m11
          m12 <- mget 12; m13 <- mget 13; g 2 7 8 13 m12 m13
          m14 <- mget 14; m15 <- mget 15; g 3 4 9 14 m14 m15
        v0 <- readArray v 0; v8 <- readArray v 8
        v1 <- readArray v 1; v9 <- readArray v 9
        v2 <- readArray v 2; v10 <- readArray v 10
        v3 <- readArray v 3; v11 <- readArray v 11
        v4 <- readArray v 4; v12 <- readArray v 12
        v5 <- readArray v 5; v13 <- readArray v 13
        v6 <- readArray v 6; v14 <- readArray v 14
        v7 <- readArray v 7; v15 <- readArray v 15
        let !nh0 = h0 `xor` v0 `xor` v8
            !nh1 = h1 `xor` v1 `xor` v9
            !nh2 = h2 `xor` v2 `xor` v10
            !nh3 = h3 `xor` v3 `xor` v11
            !nh4 = h4 `xor` v4 `xor` v12
            !nh5 = h5 `xor` v5 `xor` v13
            !nh6 = h6 `xor` v6 `xor` v14
            !nh7 = h7 `xor` v7 `xor` v15
        if lastBlk
          then pure (nh0 `xor` nh1 `xor` nh2 `xor` nh3)
          else go (offset + 128) nh0 nh1 nh2 nh3 nh4 nh5 nh6 nh7
  go 0 (iv0 `xor` 0x01010020) iv1 iv2 iv3 iv4 iv5 iv6 iv7

makeBuffer :: Int -> BS.ByteString
makeBuffer size = BSL.toStrict . BSB.toLazyByteString $ go 0 0x123456789abcdef0 mempty
  where
    go !i !st !acc
      | i >= size = acc
      | otherwise =
          let !st' = st + 0x9e3779b97f4a7c15
              !z1 = (st' `xor` (st' `shiftR` 30)) * 0xbf58476d1ce4e5b9
              !z2 = (z1 `xor` (z1 `shiftR` 27)) * 0x94d049bb133111eb
              !z3 = z2 `xor` (z2 `shiftR` 31)
          in go (i + 8) st' (acc <> BSB.word64LE z3)

scalarKernel :: Int -> Word64
scalarKernel !rounds = go 0 0x8000000000000000 (-0.0 :: Double)
  where
    go !i !acc !f
      | i >= rounds =
          let !fi = if f > 0.0 then 1 else if f < 0.0 then 2 else 3
          in acc `xor` fi
      | otherwise =
          let !sh = i .&. 63
              !a1 = acc * 6364136223846793005 + 1442695040888963407
              !a2 = a1 `xor` (a1 `shiftR` sh) `xor` (a1 `shiftL` (63 - sh))
              !x = fromIntegral ((i .&. 1023) - 512) * 0.0009765625
              !f' = f * 0.5 + (x * x - 0.125) * 0.25
          in go (i + 1) a2 f'

run01Once :: BS.ByteString -> Int -> IO Word64
run01Once !buf !hashReps = do
  let go !i !acc
        | i >= hashReps = pure (acc `xor` scalarKernel 1000000)
        | otherwise = do
            h <- blake2bXorFirst buf (fromIntegral i)
            go (i + 1) (acc `xor` h)
  go 0 0

-- ==================== 02: GC Trees + Write Barriers ====================
data Tree = Leaf !Word64 | Node !Tree !Tree !Word64

data Holder = Holder !Tree !BS.ByteString !Word64

makeTree :: Int -> Word64 -> Tree
makeTree !d !seed
  | d <= 0 = Leaf seed
  | otherwise =
      let !l = makeTree (d - 1) (seed * 3 + 1)
          !r = makeTree (d - 1) (seed * 5 + 2)
      in Node l r ((seed `xor` fromIntegral d) .&. 0xFFFF)

checkTree :: Tree -> Word64
checkTree (Leaf !v) = v
checkTree (Node !l !r !tag) = checkTree l - checkTree r + tag

run02Once :: Int -> Int -> IO Word64
run02Once !maxDepth !barrierRounds = do
  let !stretch = makeTree (maxDepth + 1) 7
      !acc0 = checkTree stretch
      !longLived = makeTree maxDepth 13
      loopDepth !d !acc
        | d > maxDepth = acc
        | otherwise =
            let !iters = 1 `shiftL` (maxDepth - d + 4)
                goI !i !chk
                  | i >= iters = chk
                  | otherwise = goI (i + 1) (chk + checkTree (makeTree d (fromIntegral i)))
            in loopDepth (d + 2) (acc * 31 + goI (0 :: Int) 0)
      !acc1 = loopDepth 4 acc0
      !numHolders = 2048
  holders <- newArray (0, numHolders - 1) (Holder (Leaf 0) "" 0) :: IO (IOArray Int Holder)
  forM_ [0..numHolders - 1] $ \i -> do
    let !lbl = BSL.toStrict . BSB.toLazyByteString $ BSB.string7 "h_" <> BSB.intDec i
    writeArray holders i (Holder (makeTree 3 (fromIntegral i)) lbl 0)
  let !sink = foldl' (\s p -> s `xor` checkTree (makeTree 11 (fromIntegral p))) 0 [0..15 :: Int]
  forM_ [0..barrierRounds - 1] $ \r ->
    forM_ [0..127] $ \k -> do
      let !idx = (r * 37 + k * 17) .&. (numHolders - 1)
      Holder _ _ !rev <- readArray holders idx
      let !lbl = BSL.toStrict . BSB.toLazyByteString $ BSB.string7 "r" <> BSB.intDec r <> BSB.string7 "_k" <> BSB.intDec k
      writeArray holders idx (Holder (makeTree 4 (fromIntegral (r * 1000 + k))) lbl (rev + 1))
  let goH !i !hAcc
        | i >= numHolders = pure hAcc
        | otherwise = do
            Holder !t !lbl !rev <- readArray holders i
            goH (i + 1) (hAcc * 33 + checkTree t + fromIntegral (BS.length lbl) + rev)
  !hAcc <- goH 0 (checkTree longLived)
  pure ((acc1 `xor` hAcc) `xor` (sink .&. 0))

-- ==================== 03: JSON AST + UTF-8 + Mutual Recursion ====================
data Json
  = JNull
  | JBool !Bool
  | JInt !Int64
  | JStr !BS.ByteString
  | JArr ![Json]
  | JObj ![(BS.ByteString, Json)]

skipWs :: BS.ByteString -> Int -> Int
skipWs !bs !p
  | p < BS.length bs && isWs (BS.index bs p) = skipWs bs (p + 1)
  | otherwise = p
  where isWs c = c == 32 || c == 9 || c == 10 || c == 13

parseStr :: BS.ByteString -> Int -> (BS.ByteString, Int)
parseStr !bs !p0 = go (p0 + 1) mempty
  where
    go !p !acc
      | p >= BS.length bs = (BSL.toStrict (BSB.toLazyByteString acc), p)
      | otherwise =
          let !c = BS.index bs p
          in if c == 34 then (BSL.toStrict (BSB.toLazyByteString acc), p + 1)
             else if c == 92 then
               let !e = BS.index bs (p + 1)
                   !b = case e of { 110 -> 10; 116 -> 9; 114 -> 13; _ -> e }
               in go (p + 2) (acc <> BSB.word8 b)
             else go (p + 1) (acc <> BSB.word8 c)

parseInt :: BS.ByteString -> Int -> (Int64, Int)
parseInt !bs !p0 =
  let (!neg, !p1) = if p0 < BS.length bs && BS.index bs p0 == 45 then (True, p0 + 1) else (False, p0)
      go !p !n
        | p < BS.length bs && BS.index bs p >= 48 && BS.index bs p <= 57 =
            go (p + 1) (n * 10 + fromIntegral (BS.index bs p - 48))
        | otherwise = (if neg then negate (fromIntegral n) else fromIntegral n, p)
  in go p1 (0 :: Word64)

upsert :: BS.ByteString -> Json -> [(BS.ByteString, Json)] -> [(BS.ByteString, Json)]
upsert !k !v [] = [(k, v)]
upsert !k !v ((ek, ev):xs)
  | ek == k = (k, v) : xs
  | otherwise = (ek, ev) : upsert k v xs

parseValue :: BS.ByteString -> Int -> (Json, Int)
parseValue !bs !p0 =
  let !p = skipWs bs p0
      !c = BS.index bs p
  in case c of
    34 -> let (!s, !p1) = parseStr bs p in (JStr s, p1)
    91 ->
      let !p1 = skipWs bs (p + 1)
      in if p1 < BS.length bs && BS.index bs p1 == 93 then (JArr [], p1 + 1)
         else let go !q !acc =
                    let (!v, !q1) = parseValue bs q
                        !q2 = skipWs bs q1
                    in if BS.index bs q2 == 44 then go (q2 + 1) (v : acc)
                       else (JArr (reverse (v : acc)), q2 + 1)
              in go p1 []
    123 ->
      let !p1 = skipWs bs (p + 1)
      in if p1 < BS.length bs && BS.index bs p1 == 125 then (JObj [], p1 + 1)
         else let go !q !acc =
                    let !q0 = skipWs bs q
                        (!k, !q1) = parseStr bs q0
                        !q2 = skipWs bs q1 + 1
                        (!v, !q3) = parseValue bs q2
                        !q4 = skipWs bs q3
                        !acc' = upsert k v acc
                    in if BS.index bs q4 == 44 then go (q4 + 1) acc'
                       else (JObj acc', q4 + 1)
              in go p1 []
    116 -> (JBool True, p + 4)
    102 -> (JBool False, p + 5)
    110 -> (JNull, p + 4)
    _   -> let (!n, !p1) = parseInt bs p in (JInt n, p1)

transformJson :: Int64 -> Json -> Json
transformJson !d j = case j of
  JNull -> JNull
  JBool b -> JBool (not b)
  JInt n -> JInt (n * 3 + d)
  JStr s -> JStr s
  JArr xs -> JArr (map (transformJson (d + 1)) xs)
  JObj fs -> JObj (map (\(k, v) -> (k, transformJson (d + 1) v)) fs)

writeEscaped :: BS.ByteString -> BSB.Builder
writeEscaped !bs = BSB.word8 34 <> go 0 mempty <> BSB.word8 34
  where
    !len = BS.length bs
    go !i !acc
      | i >= len = acc
      | otherwise =
          let !c = BS.index bs i
              !chunk = case c of
                34 -> BSB.string7 "\\\""
                92 -> BSB.string7 "\\\\"
                10 -> BSB.string7 "\\n"
                _  -> BSB.word8 c
          in go (i + 1) (acc <> chunk)

writeJson :: Json -> BSB.Builder
writeJson j = case j of
  JNull -> BSB.string7 "null"
  JBool True -> BSB.string7 "true"
  JBool False -> BSB.string7 "false"
  JInt n -> BSB.int64Dec n
  JStr s -> writeEscaped s
  JArr xs -> BSB.word8 91 <> sep xs <> BSB.word8 93
    where sep [] = mempty
          sep [x] = writeJson x
          sep (x:ys) = writeJson x <> BSB.word8 44 <> sep ys
  JObj fs -> BSB.word8 123 <> sep fs <> BSB.word8 125
    where sep [] = mempty
          sep [(k,v)] = writeEscaped k <> BSB.word8 58 <> writeJson v
          sep ((k,v):ys) = writeEscaped k <> BSB.word8 58 <> writeJson v <> BSB.word8 44 <> sep ys

countUtf8Runes :: BS.ByteString -> Word64
countUtf8Runes !bs = BS.foldl' (\acc b -> if (b .&. 0xC0) /= 0x80 then acc + 1 else acc) 0 bs

countRunesAndTags :: Json -> Set.Set BS.ByteString -> (Word64, Set.Set BS.ByteString)
countRunesAndTags j !tags = case j of
  JNull -> (1, tags)
  JBool True -> (2, tags)
  JBool False -> (3, tags)
  JInt n -> (fromIntegral (n .&. 255), tags)
  JStr s -> (countUtf8Runes s, Set.insert s tags)
  JArr xs -> foldl' (\(!a, !t) v -> let (!r, !t') = countRunesAndTags v t in (a + r, t')) (0, tags) xs
  JObj fs -> foldl' (\(!a, !t) (k, v) -> let (!r, !t') = countRunesAndTags v t in (a + countUtf8Runes k + r, t')) (0, tags) fs

fnv1a :: BS.ByteString -> Word64
fnv1a = BS.foldl' (\h b -> (h `xor` fromIntegral b) * 1099511628211) 0xcbf29ce484222325

mutualA :: Int -> Word64 -> Word64
mutualA 0 !acc = acc
mutualA !n !acc = mutualB (n - 1) (acc + fromIntegral n * 7)

mutualB :: Int -> Word64 -> Word64
mutualB 0 !acc = acc
mutualB !n !acc = mutualA (n - 1) (acc `xor` (fromIntegral n * 13))

buildFixture :: Int -> BS.ByteString
buildFixture nItems = BSL.toStrict . BSB.toLazyByteString $
  BSB.string7 "{\"records\":[" <> mconcat (map mk [0..nItems - 1]) <> BSB.string7 "]}"
  where
    mk i =
      (if i > 0 then BSB.word8 44 else mempty) <>
      BSB.string7 "{\"id\":" <> BSB.intDec i <>
      BSB.string7 ",\"name\":\"" <> tag <>
      BSB.string7 "\",\"active\":" <> BSB.string7 (if i `mod` 2 == 0 then "true" else "false") <>
      BSB.string7 ",\"meta\":{\"score\":" <> BSB.intDec (i * 17 - 500) <>
      BSB.string7 ",\"nil\":null,\"nums\":[" <> BSB.intDec i <> BSB.word8 44 <>
      BSB.intDec (i + 1) <> BSB.word8 44 <> BSB.intDec (i * 2) <> BSB.string7 "]}}"
      where
        m16 = BSB.intDec (i `mod` 16)
        tag = case i `mod` 4 of
          0 -> BSB.byteString (BS.pack [97,108,112,104,97,95,0xe9,0x9b,0xaa,95]) <> m16
          1 -> BSB.byteString (BS.pack [98,101,116,97,95,0xf0,0x9f,0x9a,0x80,95]) <> m16
          2 -> BSB.byteString (BS.pack [103,97,109,109,97,95,0xce,0xb1,0xce,0xb2,95]) <> m16
          _ -> BSB.string7 "delta\\nquote\\\"_" <> m16

run03Once :: BS.ByteString -> Int -> IO Word64
run03Once !src !reps = go 0 0
  where
    go !i !acc
      | i >= reps = pure (acc `xor` mutualA 10000 17)
      | otherwise = do
          !s <- evaluate (BS.copy src)
          let (!ast, _) = parseValue s 0
              !ast2 = transformJson 1 ast
              (!rc, !tags) = countRunesAndTags ast2 Set.empty
              !ser = BSL.toStrict (BSB.toLazyByteString (writeJson ast2))
              !h = fnv1a ser
          !acc' <- evaluate (acc * 31 + h + rc + fromIntegral (Set.size tags))
          go (i + 1) acc'

-- ==================== 04: Green Threads (forkIO) + Chan + MVar + killThread ====================
mix64 :: Word64 -> Word64
mix64 !x =
  let !z1 = x + 0x9e3779b97f4a7c15
      !z2 = (z1 `xor` (z1 `shiftR` 30)) * 0xbf58476d1ce4e5b9
      !z3 = (z2 `xor` (z2 `shiftR` 27)) * 0x94d049bb133111eb
  in z3 `xor` (z3 `shiftR` 31)

run04Once :: Int -> Int -> IO Word64
run04Once !msgsPerProd !cancelWaves = do
  ch <- newChan :: IO (Chan (Maybe Word64))
  mu <- newMVar (0 :: Word64)
  doneProds <- newMVar (0 :: Int)
  cancelled <- newIORef (0 :: Word64)
  prodDones <- mapM (\pid -> do
    d <- newEmptyMVar
    _ <- forkIO $ do
      forM_ [0..msgsPerProd - 1] $ \i ->
        writeChan ch (Just (mix64 (fromIntegral (pid * 1000000 + i))))
      cnt <- modifyMVar doneProds (\c -> pure (c + 1, c + 1))
      when (cnt == 4) $ replicateM_ 4 (writeChan ch Nothing)
      putMVar d ()
    pure d) [0..3 :: Int]
  consDones <- mapM (\_ -> do
    d <- newEmptyMVar
    _ <- forkIO $ do
      let loop !lx !lc = do
            mv <- readChan ch
            case mv of
              Nothing -> do
                let !remC = lc .&. 15
                when (remC > 0) $ modifyMVar_ mu (\s -> pure $! s + fromIntegral remC)
                putMVar d lx
              Just !v -> do
                let !lc' = lc + 1
                when ((lc' .&. 15) == 0) $ modifyMVar_ mu (\s -> pure $! s + 16)
                loop (lx `xor` v) lc'
      loop 0 (0 :: Int)
    pure d) [0..3 :: Int]
  mapM_ takeMVar prodDones
  xors <- mapM takeMVar consDones
  let !totalXor = foldl' xor 0 xors
  forM_ [1..cancelWaves] $ \_ -> do
    gate <- newEmptyMVar :: IO (MVar ())
    d1 <- newEmptyMVar
    d2 <- newEmptyMVar
    t1 <- mask_ $ forkIOWithUnmask $ \unmask ->
      (unmask (takeMVar gate) `finally` (atomicModifyIORef' cancelled (\c -> (c + 1, ())) >> putMVar d1 ()))
    t2 <- mask_ $ forkIOWithUnmask $ \unmask ->
      (unmask (takeMVar gate) `finally` (atomicModifyIORef' cancelled (\c -> (c + 1, ())) >> putMVar d2 ()))
    killThread t1
    killThread t2
    takeMVar d1
    takeMVar d2
  !totalCount <- readMVar mu
  !totalCancelled <- readIORef cancelled
  pure (totalXor `xor` mix64 totalCount `xor` mix64 (totalCancelled * 997))

-- ==================== 05: N-Body Float64 ====================
solarMass, daysPerYear :: Double
solarMass = 39.47841760435743
daysPerYear = 365.24

sqrtNR :: Double -> Double
sqrtNR !x = go 12 (if x > 1.0 then x * 0.5 else 1.0)
  where
    go :: Int -> Double -> Double
    go 0 !g = g
    go !k !g = go (k - 1) (0.5 * (g + x / g))

run05Once :: Int -> IO Word64
run05Once !steps = do
  xs <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  ys <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  zs <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  vxs <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  vys <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  vzs <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  ms <- newArray (0, 4) 0.0 :: IO (IOUArray Int Double)
  let setB i x y z vx vy vz m = do
        writeArray xs i x; writeArray ys i y; writeArray zs i z
        writeArray vxs i vx; writeArray vys i vy; writeArray vzs i vz; writeArray ms i m
  setB 0 0 0 0 0 0 0 solarMass
  setB 1 4.84143144246472090e+00 (-1.16032004402742839e+00) (-1.03622044471123109e-01)
         (1.66007664274403694e-03 * daysPerYear) (7.69901118419740425e-03 * daysPerYear) ((-6.90460016972063023e-05) * daysPerYear)
         (9.54791938424326609e-04 * solarMass)
  setB 2 8.34336671824457987e+00 4.12479856412430479e+00 (-4.03523417114321381e-01)
         ((-2.76742510726862411e-03) * daysPerYear) (4.99852801234917238e-03 * daysPerYear) (2.30417297573763929e-05 * daysPerYear)
         (2.85885980666130812e-04 * solarMass)
  setB 3 1.28943695621391310e+01 (-1.51111514016986312e+01) (-2.23307578892655734e-01)
         (2.96460137564761618e-03 * daysPerYear) (2.37847173959480950e-03 * daysPerYear) ((-2.96589568540237556e-05) * daysPerYear)
         (4.36624404335156298e-05 * solarMass)
  setB 4 1.53796971148509165e+01 (-2.59193146099879641e+01) 1.79258772950371181e-01
         (2.68067772490389322e-03 * daysPerYear) (1.62824170038242295e-03 * daysPerYear) ((-9.51592254519715870e-05) * daysPerYear)
         (5.15138902046611451e-05 * solarMass)
  let initMom !i !px !py !pz
        | i >= 5 = do writeArray vxs 0 (-px / solarMass); writeArray vys 0 (-py / solarMass); writeArray vzs 0 (-pz / solarMass)
        | otherwise = do
            vx <- readArray vxs i; vy <- readArray vys i; vz <- readArray vzs i; m <- readArray ms i
            initMom (i + 1) (px + vx * m) (py + vy * m) (pz + vz * m)
  initMom 0 0 0 0
  let calcEnergy = goI 0 0.0
        where
          goI !i !acc
            | i >= 5 = pure acc
            | otherwise = do
                mi <- readArray ms i; vx <- readArray vxs i; vy <- readArray vys i; vz <- readArray vzs i
                xi <- readArray xs i; yi <- readArray ys i; zi <- readArray zs i
                let !acc1 = acc + 0.5 * mi * (vx * vx + vy * vy + vz * vz)
                let goJ !j !a
                      | j >= 5 = pure a
                      | otherwise = do
                          mj <- readArray ms j; xj <- readArray xs j; yj <- readArray ys j; zj <- readArray zs j
                          let !dx = xi - xj; !dy = yi - yj; !dz = zi - zj
                              !dist = sqrtNR (dx * dx + dy * dy + dz * dz)
                          goJ (j + 1) (a - (mi * mj) / dist)
                !acc2 <- goJ (i + 1) acc1
                goI (i + 1) acc2
  let stepOnce !dt = do
        let goI !i
              | i >= 5 = pure ()
              | otherwise = do
                  xi <- readArray xs i; yi <- readArray ys i; zi <- readArray zs i; mi <- readArray ms i
                  vxi0 <- readArray vxs i; vyi0 <- readArray vys i; vzi0 <- readArray vzs i
                  let goJ !j !vxi !vyi !vzi
                        | j >= 5 = do writeArray vxs i vxi; writeArray vys i vyi; writeArray vzs i vzi
                        | otherwise = do
                            xj <- readArray xs j; yj <- readArray ys j; zj <- readArray zs j; mj <- readArray ms j
                            vxj <- readArray vxs j; vyj <- readArray vys j; vzj <- readArray vzs j
                            let !dx = xi - xj; !dy = yi - yj; !dz = zi - zj
                                !dsq = dx * dx + dy * dy + dz * dz
                                !dist = sqrtNR dsq
                                !mag = dt / (dsq * dist)
                                !bmj = mj * mag; !bmi = mi * mag
                            writeArray vxs j (vxj + dx * bmi)
                            writeArray vys j (vyj + dy * bmi)
                            writeArray vzs j (vzj + dz * bmi)
                            goJ (j + 1) (vxi - dx * bmj) (vyi - dy * bmj) (vzi - dz * bmj)
                  goJ (i + 1) vxi0 vyi0 vzi0
                  goI (i + 1)
        goI 0
        let upd !k
              | k >= 5 = pure ()
              | otherwise = do
                  x <- readArray xs k; y <- readArray ys k; z <- readArray zs k
                  vx <- readArray vxs k; vy <- readArray vys k; vz <- readArray vzs k
                  writeArray xs k (x + dt * vx); writeArray ys k (y + dt * vy); writeArray zs k (z + dt * vz)
                  upd (k + 1)
        upd 0
  !e0 <- calcEnergy
  let runSteps !s
        | s <= 0 = pure ()
        | otherwise = stepOnce 0.01 >> runSteps (s - 1)
  runSteps steps
  !e1 <- calcEnergy
  !x1 <- readArray xs 1
  pure (castDoubleToWord64 e0 `xor` castDoubleToWord64 e1 `xor` castDoubleToWord64 x1)

-- ==================== 06: Fannkuch-Redux ====================
run06Once :: Int -> IO Word64
run06Once !n = do
  p <- newArray (0, n - 1) 0 :: IO (IOUArray Int Int)
  q <- newArray (0, n - 1) 0 :: IO (IOUArray Int Int)
  s <- newArray (0, n - 1) 0 :: IO (IOUArray Int Int)
  forM_ [0..n - 1] $ \i -> writeArray p i i >> writeArray q i i >> writeArray s i i
  let loop !sign !maxF !tot = do
        q0 <- readArray p 0
        (!tot', !maxF') <-
          if q0 /= 0 then do
            forM_ [1..n - 1] $ \k -> readArray p k >>= writeArray q k
            let countFlips !cur !flips = do
                  qq <- readArray q cur
                  if qq == 0 then pure (tot + sign * flips, max maxF flips)
                  else do
                    writeArray q cur cur
                    when (cur >= 3) $ do
                      let rev !lo !hi
                            | lo >= hi = pure ()
                            | otherwise = do
                                a <- readArray q lo; b <- readArray q hi
                                writeArray q lo b; writeArray q hi a
                                rev (lo + 1) (hi - 1)
                      rev 1 (cur - 1)
                    countFlips qq (flips + 1)
            countFlips q0 1
          else pure (tot, maxF)
        if sign == 1 then do
          a <- readArray p 0; b <- readArray p 1
          writeArray p 0 b; writeArray p 1 a
          loop (-1) maxF' tot'
        else do
          a <- readArray p 1; b <- readArray p 2
          writeArray p 1 b; writeArray p 2 a
          let stepS !idx
                | idx >= n = pure True
                | otherwise = do
                    sx <- readArray s idx
                    if sx /= 0 then writeArray s idx (sx - 1) >> pure False
                    else if idx == n - 1 then pure True
                    else do
                      writeArray s idx idx
                      t0 <- readArray p 0
                      let sh !m
                            | m > idx = pure ()
                            | otherwise = readArray p (m + 1) >>= writeArray p m >> sh (m + 1)
                      sh 0
                      writeArray p (idx + 1) t0
                      stepS (idx + 1)
          done <- stepS 2
          if done then
            let !lo = fromIntegral (fromIntegral tot' :: Word32) :: Word64
                !hi = fromIntegral (fromIntegral maxF' :: Word32) :: Word64
            in pure (lo .|. (hi `shiftL` 32))
          else loop 1 maxF' tot'
  loop 1 0 0

-- ==================== 07: Sieve + MergeSort + Min-Heap Dijkstra ====================
fnvOffset7, fnvPrime7 :: Word64
fnvOffset7 = 14695981039346656037
fnvPrime7 = 1099511628211

fnvMix7 :: Word64 -> Word64 -> Word64
fnvMix7 !h !v = (h `xor` v) * fnvPrime7

xorshift64 :: Word64 -> Word64
xorshift64 !s0 =
  let !s1 = s0 `xor` (s0 `shiftL` 13)
      !s2 = s1 `xor` (s1 `shiftR` 7)
  in s2 `xor` (s2 `shiftL` 17)

runSieve :: Int -> IO Word64
runSieve !limit = do
  isComp <- newArray (0, limit) (0 :: Word8) :: IO (IOUArray Int Word8)
  let outer !p
        | p * p > limit = pure ()
        | otherwise = do
            c <- readArray isComp p
            when (c == 0) $ do
              let inner !m | m > limit = pure () | otherwise = writeArray isComp m 1 >> inner (m + p)
              inner (p * p)
            outer (p + 1)
  outer 2
  let collect !k !h !cnt
        | k > limit = pure (fnvMix7 h cnt)
        | otherwise = do
            c <- readArray isComp k
            if c == 0 then collect (k + 1) (fnvMix7 h (fromIntegral k)) (cnt + 1)
            else collect (k + 1) h cnt
  collect 2 fnvOffset7 0

runMergeSort :: Int -> IO Word64
runMergeSort !n = do
  a <- newArray (0, n - 1) (0 :: Int64) :: IO (IOUArray Int Int64)
  b <- newArray (0, n - 1) (0 :: Int64) :: IO (IOUArray Int Int64)
  let fill !i !st
        | i >= n = pure ()
        | otherwise = do
            let !st' = xorshift64 st
            writeArray a i (fromIntegral (st' .&. 0x7FFFFFFF))
            fill (i + 1) st'
  fill 0 0x123456789ABCDEF
  let pass !w
        | w >= n = pure ()
        | otherwise = do
            let seg !left
                  | left >= n = pure ()
                  | otherwise = do
                      let !mid = min (left + w) n
                          !right = min (left + w * 2) n
                      let merge !p !q !dst
                            | p < mid && q < right = do
                                vp <- readArray a p; vq <- readArray a q
                                if vp <= vq then writeArray b dst vp >> merge (p + 1) q (dst + 1)
                                else writeArray b dst vq >> merge p (q + 1) (dst + 1)
                            | p < mid = readArray a p >>= writeArray b dst >> merge (p + 1) q (dst + 1)
                            | q < right = readArray a q >>= writeArray b dst >> merge p (q + 1) (dst + 1)
                            | otherwise = pure ()
                      merge left mid left
                      let cp !c | c >= right = pure () | otherwise = readArray b c >>= writeArray a c >> cp (c + 1)
                      cp left
                      seg (left + w * 2)
            seg 0
            pass (w * 2)
  pass 1
  let check !j !h !prev
        | j >= n = pure (fnvMix7 h (fromIntegral prev))
        | otherwise = do
            v <- readArray a j
            when (j > 0 && prev > v) (error "sort")
            let !h' = if (j .&. 63) == 0 then fnvMix7 h (fromIntegral v) else h
            check (j + 1) h' v
  check 0 fnvOffset7 0

runDijkstra :: Int -> IO Word64
runDijkstra !vCount = do
  let !deg = 6
      !eCount = vCount * deg
  toArr <- newArray (0, eCount - 1) (0 :: Int) :: IO (IOUArray Int Int)
  wtArr <- newArray (0, eCount - 1) (0 :: Int64) :: IO (IOUArray Int Int64)
  let fillG !i !st
        | i >= eCount = pure ()
        | otherwise = do
            let !st1 = xorshift64 st
                !dst = fromIntegral ((st1 .&. 0x7FFFFFFF) `rem` fromIntegral vCount)
                !st2 = xorshift64 st1
                !w = fromIntegral (((st2 .&. 0x7FFFFFFF) `rem` 997) + 1)
            writeArray toArr i dst; writeArray wtArr i w
            fillG (i + 1) st2
  fillG 0 0x517CC1B727220A95
  let !inf = 1000000000000 :: Int64
      !maxHeap = eCount + vCount + 16
  dist <- newArray (0, vCount - 1) inf :: IO (IOUArray Int Int64)
  hk <- newArray (0, maxHeap - 1) (0 :: Int64) :: IO (IOUArray Int Int64)
  hv <- newArray (0, maxHeap - 1) (0 :: Int) :: IO (IOUArray Int Int)
  hLen <- newIORef (0 :: Int)
  let hPush !key !val = do
        idx0 <- readIORef hLen
        writeIORef hLen (idx0 + 1)
        writeArray hk idx0 key; writeArray hv idx0 val
        let up !idx
              | idx <= 0 = pure ()
              | otherwise = do
                  let !par = (idx - 1) `shiftR` 1
                  kp <- readArray hk par; ki <- readArray hk idx
                  when (kp > ki) $ do
                    vp <- readArray hv par; vi <- readArray hv idx
                    writeArray hk par ki; writeArray hk idx kp
                    writeArray hv par vi; writeArray hv idx vp
                    up par
        up idx0
      hPop = do
        tk <- readArray hk 0; tv <- readArray hv 0
        n <- (\x -> x - 1) <$> readIORef hLen
        writeIORef hLen n
        when (n > 0) $ do
          readArray hk n >>= writeArray hk 0
          readArray hv n >>= writeArray hv 0
          let down !idx = do
                let !l = idx * 2 + 1
                when (l < n) $ do
                  let !r = l + 1
                  kl <- readArray hk l
                  !best <- if r < n then do kr <- readArray hk r; pure (if kr < kl then r else l) else pure l
                  ki <- readArray hk idx; kb <- readArray hk best
                  when (ki > kb) $ do
                    vi <- readArray hv idx; vb <- readArray hv best
                    writeArray hk idx kb; writeArray hk best ki
                    writeArray hv idx vb; writeArray hv best vi
                    down best
          down 0
        pure (tk, tv)
  let runSrc !sIdx !h
        | sIdx >= 4 = pure h
        | otherwise = do
            let !src = (sIdx * (vCount `div` 4)) `mod` vCount
            forM_ [0..vCount - 1] $ \r -> writeArray dist r inf
            writeArray dist src 0
            writeIORef hLen 0
            hPush 0 src
            let relax = do
                  sz <- readIORef hLen
                  when (sz > 0) $ do
                    (!d, !cur) <- hPop
                    dc <- readArray dist cur
                    when (d <= dc) $ do
                      let !base = cur * deg
                      let edges !e
                            | e >= deg = pure ()
                            | otherwise = do
                                nxt <- readArray toArr (base + e)
                                w <- readArray wtArr (base + e)
                                let !nd = d + w
                                dn <- readArray dist nxt
                                when (nd < dn) $ writeArray dist nxt nd >> hPush nd nxt
                                edges (e + 1)
                      edges 0
                    relax
            relax
            let mixD !k !acc
                  | k >= vCount = pure acc
                  | otherwise = do
                      dk <- readArray dist k
                      mixD (k + 1) (if dk < inf then fnvMix7 acc (fromIntegral dk) else acc)
            !h' <- mixD 0 h
            runSrc (sIdx + 1) h'
  runSrc 0 fnvOffset7

run07Once :: IO Word64
run07Once = do
  !h1 <- runSieve 200000
  !h2 <- runMergeSort 65536
  !h3 <- runDijkstra 2048
  pure (h1 `xor` h2 `xor` h3)

-- ==================== Main Harness ====================
runTimed :: Int -> Int -> (Int -> IO Word64) -> IO ()
runTimed warmup runs action = do
  ref <- newIORef (0 :: Word64)
  forM_ [0..warmup - 1] $ \w -> action w >>= writeIORef ref
  forM_ [0..runs - 1] $ \r -> do
    t0 <- getMonotonicTimeNSec
    !v <- action (warmup + r)
    t1 <- getMonotonicTimeNSec
    writeIORef ref v
    let ms = fromIntegral (t1 - t0) / (1e6 :: Double)
    printf "RUN_MS=%.6f\n" ms
  v <- readIORef ref
  printf "CHECKSUM=%016x\n" v

argInt :: [String] -> Int -> Int -> Int
argInt xs idx def = if length xs > idx then read (xs !! idx) else def

-- ==================== 08..11: Parallel, Concurrent Heavy, Net/FS, Async Heavy ====================
foreign import ccall safe "hs_tcp_listen"  c_tcpListen  :: Int32 -> Ptr Int32 -> IO Int64
foreign import ccall safe "hs_tcp_accept"  c_tcpAccept  :: Int64 -> IO Int64
foreign import ccall safe "hs_tcp_connect" c_tcpConnect :: Int32 -> IO Int64
foreign import ccall safe "hs_tcp_io_all"  c_tcpIoAll   :: Int64 -> Ptr Word8 -> Int32 -> Int32 -> IO Int32
foreign import ccall safe "hs_tcp_close"   c_tcpClose   :: Int64 -> IO ()

sm64H :: Word64 -> Word64
sm64H !x =
  let !z0 = x + 0x9e3779b97f4a7c15
      !z1 = (z0 `xor` (z0 `shiftR` 30)) * 0xbf58476d1ce4e5b9
      !z2 = (z1 `xor` (z1 `shiftR` 27)) * 0x94d049bb133111eb
  in z2 `xor` (z2 `shiftR` 31)

ck08 :: Word64 -> Int -> Word64
ck08 !c !rounds = go 0 (sm64H (c * 2 + 1)) (sm64H (c * 2 + 2))
               (0.5 + fromIntegral (c `mod` 17) * 0.125)
               (1.0 + fromIntegral (c `mod` 13) * 0.25)
  where
    go :: Int -> Word64 -> Word64 -> Double -> Double -> Word64
    go !r !a !b !x !y
      | r >= rounds = sm64H (a `xor` b `xor` castDoubleToWord64 x `xor` castDoubleToWord64 y `xor` c)
      | otherwise =
          let !ri = fromIntegral r
              !a' = (a + 0x9e3779b97f4a7c15) `xor` ri
              !b' = (b + 0x517cc1b727220a95) `xor` (ri * 3 + 1)
              !x' = x * 1.0001220703125 + 0.0078125
              !y' = y * 0.9998779296875 - 0.00390625
          in go (r + 1) a' b' x' y'

run08Once :: Int -> Int -> IO Word64
run08Once !n !rounds = do
  dones <- mapM (\k -> do
    mv <- newEmptyMVar
    let !lo = n * k `div` 4
        !hi = n * (k + 1) `div` 4
    _ <- forkIO $ do
      let loop !c !acc
            | c >= hi = putMVar mv acc
            | otherwise = loop (c + 1) (acc `xor` ck08 (fromIntegral c) rounds)
      loop lo 0
    pure mv) [0..3 :: Int]
  vals <- mapM takeMVar dones
  pure (foldl' xor 0 vals)

run09Once :: Int -> IO Word64
run09Once !m = do
  q <- newTBQueueIO 256 :: IO (TBQueue Word64)
  closed <- newTVarIO False
  opsRef <- newIORef (0 :: Word64)
  accMv <- newMVar (0 :: Word64, 0 :: Word64)
  prodDones <- mapM (\pid -> do
    mv <- newEmptyMVar
    _ <- forkIO $ do
      let !base = fromIntegral pid * 1000000
      let loop !i
            | i >= m = putMVar mv ()
            | otherwise = do
                atomically $ writeTBQueue q (sm64H (base + fromIntegral i))
                loop (i + 1)
      loop 0
    pure mv) [0..3 :: Int]
  consDones <- mapM (\_ -> do
    mv <- newEmptyMVar
    _ <- forkIO $ do
      let loop !bx !bc = do
            item <- atomically $ do
              mval <- tryReadTBQueue q
              case mval of
                Just v -> pure (Just v)
                Nothing -> do
                  cl <- readTVar closed
                  if cl then pure Nothing else retry
            case item of
              Nothing -> do
                when (bc > 0) $ modifyMVar_ accMv (\(!ax, !ac) -> pure (ax `xor` bx, ac + fromIntegral bc))
                putMVar mv ()
              Just !v -> do
                atomicModifyIORef' opsRef (\o -> (o + 1, ()))
                let !bx' = bx `xor` v
                    !bc' = bc + 1
                if bc' == 4
                  then modifyMVar_ accMv (\(!ax, !ac) -> pure (ax `xor` bx', ac + 4)) >> loop 0 (0 :: Int)
                  else loop bx' bc'
      loop 0 0
    pure mv) [0..3 :: Int]
  mapM_ takeMVar prodDones
  atomically $ writeTVar closed True
  mapM_ takeMVar consDones
  (!ax, !ac) <- readMVar accMv
  waveRef <- newIORef (0 :: Word64)
  let !waves = max 8 (m `div` 250)
  let runWaves !w !wx
        | w >= waves = pure wx
        | otherwise = do
            ws <- mapM (\t -> do
              mv <- newEmptyMVar
              _ <- forkIO $ do
                replicateM_ 16 $ atomicModifyIORef' waveRef (\o -> (o + 1, ()))
                putMVar mv $! sm64H (fromIntegral (w * 17 + t))
              pure mv) [0..3 :: Int]
            xs <- mapM takeMVar ws
            runWaves (w + 1) (foldl' xor wx xs)
  !wx <- runWaves 0 0
  !ops <- readIORef opsRef
  !wv <- readIORef waveRef
  pure (ax `xor` wx `xor` sm64H ops `xor` sm64H (ac * 31 + wv))

pokeU64LE :: Ptr Word8 -> Int -> Word64 -> IO ()
pokeU64LE !p !off !v = do
  pokeByteOff p off       (fromIntegral v :: Word8)
  pokeByteOff p (off + 1) (fromIntegral (v `shiftR` 8) :: Word8)
  pokeByteOff p (off + 2) (fromIntegral (v `shiftR` 16) :: Word8)
  pokeByteOff p (off + 3) (fromIntegral (v `shiftR` 24) :: Word8)
  pokeByteOff p (off + 4) (fromIntegral (v `shiftR` 32) :: Word8)
  pokeByteOff p (off + 5) (fromIntegral (v `shiftR` 40) :: Word8)
  pokeByteOff p (off + 6) (fromIntegral (v `shiftR` 48) :: Word8)
  pokeByteOff p (off + 7) (fromIntegral (v `shiftR` 56) :: Word8)

peekU64LE :: Ptr Word8 -> Int -> IO Word64
peekU64LE !p !off = do
  b0 <- peekByteOff p off       :: IO Word8
  b1 <- peekByteOff p (off + 1) :: IO Word8
  b2 <- peekByteOff p (off + 2) :: IO Word8
  b3 <- peekByteOff p (off + 3) :: IO Word8
  b4 <- peekByteOff p (off + 4) :: IO Word8
  b5 <- peekByteOff p (off + 5) :: IO Word8
  b6 <- peekByteOff p (off + 6) :: IO Word8
  b7 <- peekByteOff p (off + 7) :: IO Word8
  pure (fromIntegral b0
        .|. (fromIntegral b1 `shiftL` 8)
        .|. (fromIntegral b2 `shiftL` 16)
        .|. (fromIntegral b3 `shiftL` 24)
        .|. (fromIntegral b4 `shiftL` 32)
        .|. (fromIntegral b5 `shiftL` 40)
        .|. (fromIntegral b6 `shiftL` 48)
        .|. (fromIntegral b7 `shiftL` 56))

bsReadU64LE :: BS.ByteString -> Int -> Word64
bsReadU64LE !bs !off =
      fromIntegral (BS.index bs off)
  .|. (fromIntegral (BS.index bs (off + 1)) `shiftL` 8)
  .|. (fromIntegral (BS.index bs (off + 2)) `shiftL` 16)
  .|. (fromIntegral (BS.index bs (off + 3)) `shiftL` 24)
  .|. (fromIntegral (BS.index bs (off + 4)) `shiftL` 32)
  .|. (fromIntegral (BS.index bs (off + 5)) `shiftL` 40)
  .|. (fromIntegral (BS.index bs (off + 6)) `shiftL` 48)
  .|. (fromIntegral (BS.index bs (off + 7)) `shiftL` 56)

run10Once :: Int -> Int -> Int -> IO Word64
run10Once !conns !reqs !numFiles = do
  (!srvSock, !port) <- alloca $ \pp -> do
    s <- c_tcpListen (fromIntegral (max 64 conns)) pp
    when (s < 0) $ error "hs_tcp_listen failed"
    p <- peek pp
    pure (s, p)
  srvDone <- newEmptyMVar
  _ <- forkOS $ do
    hs <- mapM (\_ -> do
      s <- c_tcpAccept srvSock
      when (s < 0) $ error "hs_tcp_accept failed"
      mv <- newEmptyMVar
      _ <- forkIO $ do
        allocaBytes 128 $ \buf ->
          forM_ [0..reqs - 1] $ \_ -> do
            rc1 <- c_tcpIoAll s buf 128 0
            when (rc1 /= 0) $ error "srv recv"
            forM_ [0..15] $ \w -> do
              v <- peekU64LE buf (w * 8)
              pokeU64LE buf (w * 8) (v `xor` 0x5a5a5a5a5a5a5a5a)
            rc2 <- c_tcpIoAll s buf 128 1
            when (rc2 /= 0) $ error "srv send"
        c_tcpClose s
        putMVar mv ()
      pure mv) [0..conns - 1]
    mapM_ takeMVar hs
    c_tcpClose srvSock
    putMVar srvDone ()
  cliDones <- mapM (\cid -> do
    mv <- newEmptyMVar
    _ <- forkIO $ do
      s <- c_tcpConnect port
      when (s < 0) $ error "hs_tcp_connect failed"
      !acc <- allocaBytes 128 $ \buf -> do
        let loop !rid !a
              | rid >= reqs = pure a
              | otherwise = do
                  forM_ [0..15] $ \w ->
                    pokeU64LE buf (w * 8) (sm64H ((fromIntegral cid `shiftL` 20) `xor` (fromIntegral rid `shiftL` 4) `xor` fromIntegral w))
                  rc1 <- c_tcpIoAll s buf 128 1
                  when (rc1 /= 0) $ error "cli send"
                  rc2 <- c_tcpIoAll s buf 128 0
                  when (rc2 /= 0) $ error "cli recv"
                  let mixW !w !ax
                        | w >= 16 = pure ax
                        | otherwise = peekU64LE buf (w * 8) >>= \v -> mixW (w + 1) (ax `xor` v)
                  !a' <- mixW 0 a
                  loop (rid + 1) a'
        loop 0 0
      c_tcpClose s
      putMVar mv acc
    pure mv) [0..conns - 1]
  netXor <- foldl' xor 0 <$> mapM takeMVar cliDones
  takeMVar srvDone
  let dir = "keel_bench10_hs"
  createDirectoryIfMissing True dir
  forM_ [0..numFiles - 1] $ \f -> do
    let !page = BSL.toStrict . BSB.toLazyByteString $
          mconcat [BSB.word64LE (sm64H ((fromIntegral f `shiftL` 16) `xor` fromIntegral w `xor` 0x1234)) | w <- [0..511 :: Int]]
    BS.writeFile (dir ++ "/f_" ++ show f ++ ".bin") page
  let readAll !f !fx
        | f >= numFiles = pure fx
        | otherwise = do
            let p = dir ++ "/f_" ++ show f ++ ".bin"
            !raw <- BS.readFile p
            let mixW !w !acc
                  | w >= 512 = acc
                  | otherwise = mixW (w + 1) (acc `xor` sm64H (bsReadU64LE raw (w * 8)))
            let !fx' = mixW 0 fx
            removeFile p
            readAll (f + 1) fx'
  !fsXor <- readAll 0 0
  removeDirectory dir
  pure (netXor `xor` fsXor `xor` sm64H (fromIntegral conns * 1000003 + fromIntegral reqs * 1009 + fromIntegral numFiles))

run11Once :: Int -> IO Word64
run11Once !numTasks = do
  let !sockTasks = max 1 (numTasks `div` 4)
      !timerTasks = numTasks - sockTasks
  (!srvSock, !port) <- alloca $ \pp -> do
    s <- c_tcpListen (fromIntegral (max 64 sockTasks)) pp
    when (s < 0) $ error "hs_tcp_listen failed"
    p <- peek pp
    pure (s, p)
  q <- newTBQueueIO (fromIntegral (max 16 timerTasks)) :: IO (TBQueue Word64)
  srvDone <- newEmptyMVar
  _ <- forkOS $ do
    hs <- mapM (\_ -> do
      s <- c_tcpAccept srvSock
      when (s < 0) $ error "hs_tcp_accept failed"
      mv <- newEmptyMVar
      _ <- forkIO $ do
        allocaBytes 32 $ \buf ->
          forM_ [0..3 :: Int] $ \_ -> do
            rc1 <- c_tcpIoAll s buf 32 0
            when (rc1 /= 0) $ error "srv11 recv"
            forM_ [0..3] $ \w -> do
              v <- peekU64LE buf (w * 8)
              pokeU64LE buf (w * 8) (v `xor` 0xa5a5a5a5a5a5a5a5)
            rc2 <- c_tcpIoAll s buf 32 1
            when (rc2 /= 0) $ error "srv11 send"
        c_tcpClose s
        putMVar mv ()
      pure mv) [0..sockTasks - 1]
    mapM_ takeMVar hs
    c_tcpClose srvSock
    putMVar srvDone ()
  cliDones <- mapM (\cid -> do
    mv <- newEmptyMVar
    _ <- forkIO $ do
      s <- c_tcpConnect port
      when (s < 0) $ error "hs_tcp_connect failed"
      !acc <- allocaBytes 32 $ \buf -> do
        let loop !rid !a
              | rid >= 4 = pure a
              | otherwise = do
                  forM_ [0..3] $ \w ->
                    pokeU64LE buf (w * 8) (sm64H ((fromIntegral cid `shiftL` 12) `xor` (fromIntegral rid `shiftL` 4) `xor` fromIntegral w `xor` 0x77))
                  rc1 <- c_tcpIoAll s buf 32 1
                  when (rc1 /= 0) $ error "cli11 send"
                  rc2 <- c_tcpIoAll s buf 32 0
                  when (rc2 /= 0) $ error "cli11 recv"
                  let mixW !w !ax
                        | w >= 4 = pure ax
                        | otherwise = peekU64LE buf (w * 8) >>= \v -> mixW (w + 1) (ax `xor` v)
                  !a' <- mixW 0 a
                  loop (rid + 1) a'
        loop (0 :: Int) 0
      c_tcpClose s
      putMVar mv acc
    pure mv) [0..sockTasks - 1]
  tDones <- mapM (\tid -> do
    mv <- newEmptyMVar
    _ <- forkIO $ do
      if tid `mod` 16 == 0 then threadDelay 1000 else yield
      atomically $ writeTBQueue q (sm64H (fromIntegral tid * 131 + 0x55))
      putMVar mv ()
    pure mv) [0..timerTasks - 1]
  sockXor <- foldl' xor 0 <$> mapM takeMVar cliDones
  mapM_ takeMVar tDones
  takeMVar srvDone
  let drain !k !acc
        | k >= timerTasks = pure acc
        | otherwise = do
            v <- atomically $ readTBQueue q
            drain (k + 1) (acc `xor` v)
  !timerXor <- drain 0 0
  pure (sockXor `xor` timerXor `xor` sm64H (fromIntegral numTasks * 7919 + 17))

main :: IO ()
main = do
  args <- getArgs
  case args of
    ("01":rest) -> do
      let !buf = makeBuffer 1048576
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run01Once buf (argInt rest 2 4))
    ("02":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run02Once (argInt rest 2 14) (argInt rest 3 120))
    ("03":rest) -> do
      let !src = buildFixture 250
          !reps = argInt rest 2 10
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run03Once src reps)
    ("04":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run04Once (argInt rest 2 5000) (argInt rest 3 100))
    ("05":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 5) (\_ -> run05Once (argInt rest 2 100000))
    ("06":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 5) (\_ -> run06Once (argInt rest 2 9))
    ("07":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 5) (\_ -> run07Once)
    ("08":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run08Once (argInt rest 2 4096) (argInt rest 3 256))
    ("09":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run09Once (argInt rest 2 25000))
    ("10":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run10Once (argInt rest 2 16) (argInt rest 3 256) (argInt rest 4 128))
    ("11":rest) ->
      runTimed (argInt rest 0 1) (argInt rest 1 3) (\_ -> run11Once (argInt rest 2 512))
    _ -> error "Usage: Bench <01..11> ..."
