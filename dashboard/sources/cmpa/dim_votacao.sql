select * from read_parquet('../data/export/dim_votacao.parquet') where resultado_categoria <> 'invalida'
