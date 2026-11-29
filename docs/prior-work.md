# ACMと既存のエッジ先行解法・3-styleの比較

## Philip Marshallの解法

Marshallの解法は、最初のクロスを作り、中段と上段のエッジを処理する。第3段階の終了時には全12エッジの位置と向きが揃う。ここがACMのPhase Eと同じ境界である。第4段階では上面のコーナー3個を循環させる8手の公式を使い、必要に応じて準備回転で対象を入れ替え、公式の後で準備回転を戻す。5個のコーナーを揃えたら、第5段階で残りを仕上げる。[Marshallによる全体の構成](https://helm.lu/cube/MarshallPhilipp/index.htm)・[第3段階の完了条件](https://helm.lu/cube/MarshallPhilipp/step_three.htm)・[第4段階の準備回転](https://helm.lu/cube/MarshallPhilipp/step_four.htm)・[第5段階](https://helm.lu/cube/MarshallPhilipp/step_five.htm)

**エッジの4手は、逆操作と持ち替えで一致する。** Marshallが記した一例は `F R' F' R`。ACMのαの逆操作 `R U' R' U` を、R→F、U→R、F→Uとなる向きに持ち替えて読み直すと、同じ4手が得られる。どちらも1つのコーナーに接する3エッジを循環させ、コーナーの移動は許す。[MarshallのEdge Piece Series](https://helm.lu/cube/MarshallPhilipp/edge_piece_series.htm)

**コーナーの8手は、持ち替えた後に開始位置をずらすと一致する。** Marshallの「上面を右へ」で始まる例を、本人の図と8段階の回転方向から標準記法に書き直すと `U R U' L' U R' U' L` となる。ACMのβを R→U、U→R、F→B と持ち替えると `U' L | U R U' L' U R'` で、縦線の左の2手を末尾に移したものがMarshallの8手である。これは共役に当たる。一般に手順が `P Q` なら、`P⁻¹ (P Q) P = Q P`。元のβが動かす3個には空間対角の両端が含まれるが、Marshallの例が動かす3個は同じ面にある。この配置の違いは、持ち替えと逆操作だけでは消えない。[MarshallのCorner Piece Series](https://helm.lu/cube/MarshallPhilipp/corner_piece_series.htm)

## 目隠し解法の3-style

J Permの3-style解説では、毎回使う基準位置（バッファー）と、記憶した2文字が指すステッカーを使い、1回の交換子で3ピースを循環させる。ACMの計算機版は対象3個を盤面ごとに選べる。Beyer–Hardwickのコーナー表には固定バッファーからの378通りが掲載され、`(URB UFR LDF)` の8手はACMのβの逆操作 `U R' D R U' R' D' R` と一致する。Beyer–Hardwickのエッジ表には中層・複数層を回す手順も含まれるため、手数をACMと比較するときは同じ数え方に揃える必要がある。[J Permの3-style解説](https://www.jperm.net/bld/faster)・[Beyer–Hardwickのコーナー表](https://www.speedcubing.com/chris/bhcorners.html)・[同エッジ表](https://www.speedcubing.com/chris/bhedges.html)

今回確認した資料だけで、全エッジを先に揃える構成、2種類の基本手順、準備回転の利用には具体的な先例がある。ACMについて今後比較できるのは、同じ盤面からどの3個と準備回転を選ぶか、その選択が手数や人間の判断時間にどう影響するかである。
