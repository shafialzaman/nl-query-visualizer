using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Caching.Memory;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Serialization;

var builder = WebApplication.CreateBuilder(args);

// Add services
builder.Services.AddMemoryCache();
builder.Services.AddCors(options =>
{
    options.AddDefaultPolicy(policy =>
    {
        policy.AllowAnyOrigin()
              .AllowAnyMethod()
              .AllowAnyHeader();
    });
});

var app = builder.Build();

app.UseCors();

// ============================================================================
// Models
// ============================================================================

public record SqlRequest(string Query);

public record ValidationResponse(
    bool Valid,
    string Message,
    double RiskScore = 0.0,
    double EstimatedCost = 0.0,
    bool Cached = false);

public record CostEstimate(
    long BytesProcessed,
    double EstimatedCostUsd,
    string RiskLevel);

// ============================================================================
// SQL Validator Service
// ============================================================================

public class SqlValidatorService
{
    private readonly IMemoryCache _cache;
    private readonly ILogger<SqlValidatorService> _logger;

    // Forbidden SQL operations
    private static readonly string[] ForbiddenKeywords =
    {
        "DELETE", "UPDATE", "INSERT", "DROP", "TRUNCATE",
        "ALTER", "CREATE", "GRANT", "REVOKE", "EXEC", "EXECUTE",
        "XP_", "SP_", "OPENROWSET", "OPENQUERY", "BULK INSERT"
    };

    // Dangerous patterns (SQL injection attempts)
    private static readonly string[] DangerousPatterns =
    {
        "--", ";--", "/*", "*/", "@@", "@",
        "CHAR(", "NCHAR(", "VARCHAR(", "NVARCHAR(",
        "CONVERT(", "CAST(", "EXEC(", "EXECUTE(",
        "WAITFOR", "DELAY", "BENCHMARK", "SLEEP(",
        "UNION SELECT", "UNION ALL SELECT",
        "INTO OUTFILE", "INTO DUMPFILE",
        "LOAD_FILE", "LOAD DATA"
    };

    public SqlValidatorService(IMemoryCache cache, ILogger<SqlValidatorService> logger)
    {
        _cache = cache;
        _logger = logger;
    }

    public ValidationResponse Validate(string sql)
    {
        // Check cache first
        string hash = ComputeHash(sql);
        if (_cache.TryGetValue(hash, out ValidationResponse? cachedResult))
        {
            return cachedResult! with { Cached = true };
        }

        // Perform validation
        var result = PerformValidation(sql);

        // Cache valid results
        if (result.Valid)
        {
            _cache.Set(hash, result, TimeSpan.FromMinutes(10));
        }

        return result;
    }

    private ValidationResponse PerformValidation(string sql)
    {
        string sqlUpper = sql.ToUpperInvariant();
        double riskScore = 0.0;

        // Check for forbidden keywords
        foreach (var keyword in ForbiddenKeywords)
        {
            if (ContainsKeyword(sqlUpper, keyword))
            {
                _logger.LogWarning("Forbidden keyword detected: {Keyword}", keyword);
                return new ValidationResponse(
                    Valid: false,
                    Message: $"Forbidden SQL operation: {keyword}",
                    RiskScore: 1.0
                );
            }
        }

        // Check for dangerous patterns
        foreach (var pattern in DangerousPatterns)
        {
            if (sqlUpper.Contains(pattern.ToUpperInvariant()))
            {
                riskScore += 0.2;
                _logger.LogWarning("Dangerous pattern detected: {Pattern}", pattern);
            }
        }

        if (riskScore >= 0.6)
        {
            return new ValidationResponse(
                Valid: false,
                Message: "Query contains potentially dangerous patterns",
                RiskScore: riskScore
            );
        }

        // Must be a SELECT query
        var trimmed = sqlUpper.TrimStart();
        if (!trimmed.StartsWith("SELECT") && !trimmed.StartsWith("WITH"))
        {
            return new ValidationResponse(
                Valid: false,
                Message: "Only SELECT queries are allowed",
                RiskScore: 0.8
            );
        }

        // Check for LIMIT or aggregation
        bool hasLimit = sqlUpper.Contains("LIMIT");
        bool hasAggregation = HasAggregation(sqlUpper);

        if (!hasLimit && !hasAggregation)
        {
            return new ValidationResponse(
                Valid: false,
                Message: "Query must include LIMIT clause or aggregation function for safety",
                RiskScore: 0.5
            );
        }

        // Check for SELECT *
        if (sqlUpper.Contains("SELECT *"))
        {
            riskScore += 0.1;
        }

        // Check for missing WHERE clause (potential full table scan)
        if (!sqlUpper.Contains("WHERE") && !hasAggregation)
        {
            riskScore += 0.2;
        }

        return new ValidationResponse(
            Valid: true,
            Message: "Query validated successfully",
            RiskScore: riskScore
        );
    }

    private static bool ContainsKeyword(string sql, string keyword)
    {
        // Check if keyword exists as a standalone word
        int index = sql.IndexOf(keyword, StringComparison.OrdinalIgnoreCase);
        if (index < 0) return false;

        // Check if it's a standalone word (not part of another word)
        bool startOk = index == 0 || !char.IsLetterOrDigit(sql[index - 1]);
        bool endOk = index + keyword.Length >= sql.Length ||
                     !char.IsLetterOrDigit(sql[index + keyword.Length]);

        return startOk && endOk;
    }

    private static bool HasAggregation(string sql)
    {
        string[] aggregations = { "COUNT(", "SUM(", "AVG(", "MAX(", "MIN(", "GROUP BY" };
        return aggregations.Any(agg => sql.Contains(agg));
    }

    private static string ComputeHash(string input)
    {
        using var sha256 = SHA256.Create();
        byte[] bytes = sha256.ComputeHash(Encoding.UTF8.GetBytes(input));
        return Convert.ToHexString(bytes);
    }
}

// ============================================================================
// Query Rewriter Service
// ============================================================================

public class QueryRewriterService
{
    public string RewriteForSafety(string sql)
    {
        string result = sql;

        // Add LIMIT if missing and no aggregation
        string upper = sql.ToUpperInvariant();
        bool hasLimit = upper.Contains("LIMIT");
        bool hasAggregation = upper.Contains("COUNT(") || upper.Contains("SUM(") ||
                              upper.Contains("AVG(") || upper.Contains("GROUP BY");

        if (!hasLimit && !hasAggregation)
        {
            result = result.TrimEnd().TrimEnd(';') + " LIMIT 1000";
        }

        return result;
    }

    public string OptimizeQuery(string sql)
    {
        // Simple optimizations
        string result = sql;

        // Replace SELECT * with explicit columns hint
        // (In production, you'd actually parse and rewrite)

        return result;
    }
}

// ============================================================================
// Cost Estimator Service
// ============================================================================

public class CostEstimatorService
{
    // BigQuery pricing: $5 per TB
    private const double PricePerTB = 5.0;
    private const long BytesPerTB = 1099511627776; // 1 TB in bytes

    public CostEstimate EstimateCost(long bytesProcessed)
    {
        double costUsd = (bytesProcessed / (double)BytesPerTB) * PricePerTB;

        string riskLevel = costUsd switch
        {
            < 0.01 => "low",
            < 0.10 => "medium",
            < 1.00 => "high",
            _ => "critical"
        };

        return new CostEstimate(bytesProcessed, costUsd, riskLevel);
    }
}

// ============================================================================
// API Endpoints
// ============================================================================

// Register services
builder.Services.AddSingleton<SqlValidatorService>();
builder.Services.AddSingleton<QueryRewriterService>();
builder.Services.AddSingleton<CostEstimatorService>();

// Rebuild app with services
var app2 = builder.Build();
app2.UseCors();

// Health check
app2.MapGet("/health", () => new { Status = "healthy", Service = "SqlGuardService" });

// Validate SQL
app2.MapPost("/validate", (
    [FromBody] SqlRequest request,
    [FromServices] SqlValidatorService validator) =>
{
    if (string.IsNullOrWhiteSpace(request.Query))
    {
        return Results.BadRequest(new ValidationResponse(false, "Query cannot be empty", 1.0));
    }

    var result = validator.Validate(request.Query);

    if (!result.Valid)
    {
        return Results.BadRequest(result);
    }

    return Results.Ok(result);
});

// Rewrite query for safety
app2.MapPost("/rewrite", (
    [FromBody] SqlRequest request,
    [FromServices] QueryRewriterService rewriter) =>
{
    if (string.IsNullOrWhiteSpace(request.Query))
    {
        return Results.BadRequest(new { Error = "Query cannot be empty" });
    }

    string rewritten = rewriter.RewriteForSafety(request.Query);
    return Results.Ok(new { Original = request.Query, Rewritten = rewritten });
});

// Estimate cost
app2.MapPost("/estimate-cost", (
    [FromBody] CostRequest request,
    [FromServices] CostEstimatorService estimator) =>
{
    var estimate = estimator.EstimateCost(request.BytesProcessed);
    return Results.Ok(estimate);
});

// Validate and rewrite in one call
app2.MapPost("/validate-and-rewrite", (
    [FromBody] SqlRequest request,
    [FromServices] SqlValidatorService validator,
    [FromServices] QueryRewriterService rewriter) =>
{
    if (string.IsNullOrWhiteSpace(request.Query))
    {
        return Results.BadRequest(new { Error = "Query cannot be empty" });
    }

    // First validate
    var validation = validator.Validate(request.Query);

    if (!validation.Valid)
    {
        // Try rewriting and validating again
        string rewritten = rewriter.RewriteForSafety(request.Query);
        var revalidation = validator.Validate(rewritten);

        if (revalidation.Valid)
        {
            return Results.Ok(new
            {
                Valid = true,
                OriginalQuery = request.Query,
                RewrittenQuery = rewritten,
                WasRewritten = true,
                validation.RiskScore
            });
        }

        return Results.BadRequest(validation);
    }

    return Results.Ok(new
    {
        Valid = true,
        OriginalQuery = request.Query,
        RewrittenQuery = request.Query,
        WasRewritten = false,
        validation.RiskScore
    });
});

// Cache stats
app2.MapGet("/cache-stats", ([FromServices] IMemoryCache cache) =>
{
    // Note: MemoryCache doesn't expose stats directly
    // In production, use a custom cache wrapper
    return Results.Ok(new { Message = "Cache is active" });
});

app2.Run();

public record CostRequest(long BytesProcessed);
