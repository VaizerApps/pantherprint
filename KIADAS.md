# Beta 37 kiadás

Az RPM kötelező függősége a printing-system képesség. A függőségfeloldó a hiányzó nyomtatási rendszert telepíti a beállított tárolókból. A telepítés jogosultságot és működő tárolót igényelhet.

A csomag nem javítja bizonyítottan a HP M1536dnf szkenner I/O-hibáját. Az Epson L3150 tintaszintje továbbra is ismeretlen, ha a készülék nem közöl mennyiséget.

Az építés és aláírás a kiadó gépén történik. A privát kulcs helyben marad.

1. Futtasd a kiadási szkriptet új kimeneti könyvtárral. A szkript tesztel, épít és aláír.
2. Töltsd fel az RPM-et és az .asc fájlt. A két valódi Drive-azonosítóval készíts aláírt jegyzéket a kiadas/jegyzek.py programmal.
3. Ellenőrizd a frissítést tesztgépen. Az éles jegyzék két meglévő fájlját csak az ellenőrzés után cseréld a kiadáskor.

A nyomtatást tényleges papírnyomtatással is ellenőrizni kell.
