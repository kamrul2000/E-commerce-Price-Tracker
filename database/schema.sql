/* ------------------------------------------------------------------ *
 *  PriceTracker schema (SQL Server 2022)
 *  Run against the PriceTracker database. Idempotent: safe to re-run.
 * ------------------------------------------------------------------ */

/* ---- Products: one row per distinct (Name, Unit) ----------------- */
IF OBJECT_ID(N'dbo.Products', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Products
    (
        ProductId   INT IDENTITY(1,1) PRIMARY KEY,
        Keyword     NVARCHAR(100)  NOT NULL,
        Name        NVARCHAR(400)  NOT NULL,
        Unit        NVARCHAR(100)  NULL,
        ImageUrl    NVARCHAR(1000) NULL,
        ProductUrl  NVARCHAR(1000) NULL,
        CreatedAt   DATETIME2(0)   NOT NULL CONSTRAINT DF_Products_CreatedAt DEFAULT SYSUTCDATETIME()
    );
END;
GO

/* Unique key used by the MERGE upsert. Unit can be NULL, so normalise
   NULL -> '' in a computed column to keep the unique index well-defined. */
IF COL_LENGTH(N'dbo.Products', N'UnitKey') IS NULL
BEGIN
    ALTER TABLE dbo.Products
        ADD UnitKey AS (ISNULL(Unit, N'')) PERSISTED;
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'UX_Products_Name_Unit'
               AND object_id = OBJECT_ID(N'dbo.Products'))
BEGIN
    CREATE UNIQUE INDEX UX_Products_Name_Unit
        ON dbo.Products (Name, UnitKey);
END;
GO

/* ---- PriceHistory: one row per product per scrape (time series) --- */
IF OBJECT_ID(N'dbo.PriceHistory', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.PriceHistory
    (
        PriceId      BIGINT IDENTITY(1,1) PRIMARY KEY,
        ProductId    INT            NOT NULL,
        Price        DECIMAL(10,2)  NULL,
        OldPrice     DECIMAL(10,2)  NULL,
        DeliveryTime NVARCHAR(100)  NULL,
        ScrapedAt    DATETIME2(0)   NOT NULL,
        CONSTRAINT FK_PriceHistory_Products
            FOREIGN KEY (ProductId) REFERENCES dbo.Products (ProductId)
    );
    CREATE INDEX IX_PriceHistory_Product_Time
        ON dbo.PriceHistory (ProductId, ScrapedAt);
END;
GO

/* ---- vw_LatestPrices: most recent price row per product ----------- */
CREATE OR ALTER VIEW dbo.vw_LatestPrices
AS
    SELECT  p.ProductId,
            p.Keyword,
            p.Name,
            p.Unit,
            ph.Price,
            ph.OldPrice,
            ph.DeliveryTime,
            ph.ScrapedAt,
            p.ProductUrl,
            p.ImageUrl
    FROM    dbo.Products p
    CROSS APPLY (
        SELECT TOP (1) *
        FROM   dbo.PriceHistory h
        WHERE  h.ProductId = p.ProductId
        ORDER BY h.ScrapedAt DESC, h.PriceId DESC
    ) ph;
GO

/* ---- vw_PriceChanges: consecutive scrapes where the price moved --- */
CREATE OR ALTER VIEW dbo.vw_PriceChanges
AS
    WITH History AS
    (
        SELECT  ph.ProductId,
                ph.Price,
                ph.ScrapedAt,
                LAG(ph.Price)     OVER (PARTITION BY ph.ProductId ORDER BY ph.ScrapedAt, ph.PriceId) AS PrevPrice,
                LAG(ph.ScrapedAt) OVER (PARTITION BY ph.ProductId ORDER BY ph.ScrapedAt, ph.PriceId) AS PrevScrapedAt
        FROM    dbo.PriceHistory ph
    )
    SELECT  p.ProductId,
            p.Keyword,
            p.Name,
            p.Unit,
            h.PrevPrice,
            h.Price                       AS NewPrice,
            (h.Price - h.PrevPrice)       AS PriceDelta,
            h.PrevScrapedAt,
            h.ScrapedAt                   AS ChangedAt
    FROM    History h
    JOIN    dbo.Products p ON p.ProductId = h.ProductId
    WHERE   h.PrevPrice IS NOT NULL
      AND   h.Price IS NOT NULL
      AND   h.Price <> h.PrevPrice;
GO
