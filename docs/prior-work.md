# ACMで使える手順と、その先行研究

David Singmasterの『Notes on Rubik's “Magic Cube”』米国初版（1981年）には、先に全エッジを配置し、交換子を組み合わせてコーナーを揃える解き方がすでに記録されている。同じページの4手はαと持ち替え・逆操作で一致する。手順の先頭を末尾へ移す循環シフトも、他の手順とつないだときに回転を相殺する方法として解説されている。[印刷17頁・エッジ先行と4手](https://maths-people.anu.edu.au/~burkej/cube/singmaster.pdf#page=23)・[印刷36頁・循環シフト](https://maths-people.anu.edu.au/~burkej/cube/singmaster.pdf#page=42)

## 対象のピースだけを動かす具体的な手順

各行で、その手順の逆を完成状態に施して初期状態を作った。「ACM」はv0.3の24方位版が**同じ初期状態**から使ったエッジ段階とコーナー段階の手数である。HTMでは180°も1手。括弧の右肩は手順の反復回数を表す。表の位置と向きはピースモデルと独立したステッカーモデルの両方で確認した。[再現テスト](../tests/test_published_algorithms.py)

| 動かすピース | 公開手順 | HTM | ACMのエッジ＋コーナー | 原典 |
|---|---|---:|---:|---|
| UF → UB → DF → UF。全コーナーと全ピースの向きを保つ | `R L' U2 L R' F2` | 6 | 10＋16＝26 | [Varga・Friedの手順、Singmaster印刷25頁](https://maths-people.anu.edu.au/~burkej/cube/singmaster.pdf#page=31) |
| UFとDF、URとDRを同時に交換。全コーナーと全ピースの向きを保つ | `(F2 R2)³` | 6 | 18＋20＝38 | [Richard Carrの目隠し解法](https://ws.binghamton.edu/fridrich/Richard/blindfoldtechnique.html) |
| 位置を保ったままURとUBだけを反転 | `B' U2 B2 U B' U' B' U2 F R B R' F'` | 13 | 8＋16＝24 | [Singmaster印刷44頁「Flips」](https://maths-people.anu.edu.au/~burkej/cube/singmaster.pdf#page=50) |
| 上面の対角にあるURFとULBだけを逆向きにねじる | `(U2 B R' D2 R B')²` | 12 | 0＋16＝16 | [Singmaster印刷44頁「Twists」](https://maths-people.anu.edu.au/~burkej/cube/singmaster.pdf#page=50) |
| 隣り合うURFとUBRだけを逆向きにねじる | `Z U Z⁻¹ U'`、`Z = R' D R F D F'` | 14 | 0＋16＝16 | [Bill McKeemanが1980年に記録したAdam Kerteszの解法](https://www.math.rwth-aachen.de/~Martin.Schoenert/Cube-Lovers/Bill_McKeeman__A_Top-Middle-Bottom_solution.html) |
| DLF → UBR → DFR → DLF。対象3個の向きも変わり、全エッジを保つ | `F' U F D F' U' F D'` | 8 | 0＋8＝8 | [Ryan Heise「Corner 3-cycles」Example 1](https://www.ryanheise.com/cube/corner_3_cycles.html) |

Carrの局面では、開始時に8コーナーとも完成している。ACMはα系でエッジを18手で揃え、その途中で動いたコーナーを20手で戻した。`F2 R2` の3回反復ならコーナーも元に戻るので、エッジが揃った6手目がそのまま完成になる。別の例では、純反転の13手はACMのエッジ段階の8手より長くても、後段まで数えると11手短い。これは意図的に選んだ局面での比較である。一様ランダム状態で平均をどこまで改善するかは、新しい評価用シードで測る課題として残る。

Carrの行は次のコードで追試できる。他の行も `word` に原典の手順を展開して同じように測れる。

```python
from acm.cubie import SOLVED, apply, inverse
from acm.frames import solve_frames
from acm.reduce import normalized

word = ("F2", "R2") * 3
initial = apply(SOLVED, inverse(word))
print([sum(len(normalized(m)) for m in phase) for phase in solve_frames(initial)])
# [18, 20]
```

## Philip Marshallの解法

Marshallの解法は、最初のクロスを作り、中段と上段のエッジを処理する。第3段階の終了時には全12エッジの位置と向きが揃う。ここがACMのPhase Eと同じ境界である。第4段階では上面のコーナー3個を循環させる8手の公式を使い、必要に応じて準備回転で対象を入れ替え、公式の後で準備回転を戻す。5個のコーナーを揃えたら、第5段階で残りを仕上げる。[Marshallによる全体の構成](https://helm.lu/cube/MarshallPhilipp/index.htm)・[第3段階の完了条件](https://helm.lu/cube/MarshallPhilipp/step_three.htm)・[第4段階の準備回転](https://helm.lu/cube/MarshallPhilipp/step_four.htm)・[第5段階](https://helm.lu/cube/MarshallPhilipp/step_five.htm)

**エッジの4手は、逆操作と持ち替えで一致する。** Marshallが記した一例は `F R' F' R`。ACMのαの逆操作 `R U' R' U` を、R→F、U→R、F→Uとなる向きに持ち替えて読み直すと、同じ4手が得られる。どちらも1つのコーナーに接する3エッジを循環させ、コーナーの移動は許す。[MarshallのEdge Piece Series](https://helm.lu/cube/MarshallPhilipp/edge_piece_series.htm)

**コーナーの8手は、持ち替えた後に開始位置をずらすと一致する。** Marshallの「上面を右へ」で始まる例を、本人の図と8段階の回転方向から標準記法に書き直すと `U R U' L' U R' U' L` となる。ACMのβを R→U、U→R、F→B と持ち替えると `U' L | U R U' L' U R'` で、縦線の左の2手を末尾に移したものがMarshallの8手である。これは共役に当たる。一般に手順が `P Q` なら、`P⁻¹ (P Q) P = Q P`。元のβが動かす3個には空間対角の両端が含まれるが、Marshallの例が動かす3個は同じ面にある。この配置の違いは、持ち替えと逆操作だけでは消えない。[MarshallのCorner Piece Series](https://helm.lu/cube/MarshallPhilipp/corner_piece_series.htm)

## 目隠し解法の3-style

J Permの3-style解説では、毎回使う基準位置（バッファー）と、記憶した2文字が指すステッカーを使い、1回の交換子で3ピースを循環させる。ACMの計算機版は対象3個を盤面ごとに選べる。Beyer–Hardwickのコーナー表には固定バッファーからの378通りが掲載され、`(URB UFR LDF)` の8手はACMのβの逆操作 `U R' D R U' R' D' R` と一致する。Beyer–Hardwickのエッジ表には中層・複数層を回す手順も含まれるため、手数をACMと比較するときは同じ数え方に揃える必要がある。[J Permの3-style解説](https://www.jperm.net/bld/faster)・[Beyer–Hardwickのコーナー表](https://www.speedcubing.com/chris/bhcorners.html)・[同エッジ表](https://www.speedcubing.com/chris/bhedges.html)

今回確認した資料だけで、全エッジを先に揃える構成、2種類の基本手順、準備回転の利用には具体的な先例がある。ACMについて今後比較できるのは、同じ盤面からどの3個と準備回転を選ぶか、その選択が手数や人間の判断時間にどう影響するかである。

## 盤面を見て手を選ぶ方法

- **Heise法。** ブロックを作った後に全エッジを先に揃える分岐があり、残った最大5コーナーをエッジ保存の交換子で解く。著者の3点循環の例1は表の8手で、F面を右、U面を下へ持ち替えるとACMのβと8手すべて一致する。解説では、3個の位置に加えて、取り出すコーナーのステッカーがどこを向いて戻るかから、挿入に使う3手を選ぶ。[エッジ先行の分岐](https://www.ryanheise.com/cube/edges_first.html)・[コーナー3点循環の作り方](https://www.ryanheise.com/cube/corner_3_cycles.html)
- **Petrus法。** 2×2×3ブロックを作った後、残り7エッジについて、自由に回せる2面だけを使って正しいセンター間に運んだときの向きを判定する。向きが合わないエッジを2個ずつ直す例は `F' U' F` の3手。この3手はエッジ4個の位置も循環させる。ACMで位置を保ったまま行う表の13手の反転とは、使える局面が異なる。[Lars Petrus、Step 3](https://lar5.com/cube/fas3.html)
- **Roux法。** 最後の6エッジでは、まず向きを直し、左右の上エッジUL・URを置いてから中層を仕上げる。著者は向きを直す段階でUL・URの行方も追い、後に必要な手を減らす方法を説明している。ACMにも、エッジの向きを直す候補を次に置きたいピースの位置で比較する発想を応用できる。Rouxの手順には中央層回転 `M` があり、外側6面で数えた表のHTMと比較するには換算が要る。[Gilles Roux、第4段階](http://grrroux.free.fr/method/Step_4.html)

## 総手数を減らすための探索法

- **FMCのインサーション。** Sebastiano Trontoは、あと3コーナーだけが残る仮の手順を作り、その途中で交換子を入れられる位置を調べる。前後の回転と相殺が起きる位置なら、8手の交換子でも解答全体の増分は8手より小さくなる。ACMで試す場合は、挿入・相殺後の実行列でも全面クロスの境界を保てるか検算する必要がある。[Tronto『Fewest Moves Tutorial』§2.4.1](https://fmcsolves.cubing.net/fmc_tutorial_ENG_v3.pdf#page=25)
- **Kociembaの二段階探索。** コーナーとエッジの向きが揃い、中層4エッジが中層に入った状態を複数探す。第1段階が少し長くても、第2段階を含めた総手数が短くなる候補を採る。Rokickiの実装は、そこまでの手数と残り手数の下限の和が暫定解以上なら、探索を打ち切る。ACMにも、異なるコーナー配置を残して全面クロスに達する複数の手順を比べる余地がある。Kociembaの境界では中層内のエッジ順序は自由なので、手数の上限や距離表はそのまま流用できない。[Kociemba本人の解説](https://kociemba.org/twophase)・[Rokickiの枝刈り表](https://cube20.org/src/phase2prune.pdf)
