package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"opal-api/internal/app"
	"opal-api/internal/modules/events"
	"opal-api/internal/platform/config"
	"opal-api/internal/platform/messaging"
	"opal-api/internal/platform/observability"
	"opal-api/internal/platform/playback"
)

func main() {
	cfg := config.Load()
	logger := newLogger(cfg.LogLevel)
	metrics := observability.NewMetrics()

	// Phase 2: swap MemoryStore for MongoDB/Postgres and LogPublisher for NATS JetStream.
	handler := app.NewHandler(cfg, app.Dependencies{
		EventStore: events.NewMemoryStore(),
		URLs:       playback.NewOriginURLProvider(cfg),
		Publisher:  messaging.NewLogPublisher(logger),
		Metrics:    metrics,
		Logger:     logger,
	})

	srv := &http.Server{
		Addr:              cfg.ListenAddr,
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	go func() {
		logger.Info("opal_api_starting", "addr", cfg.ListenAddr, "auth_mode", cfg.AuthMode)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("opal_api_listen_failed", "err", err)
			os.Exit(1)
		}
	}()

	<-ctx.Done()
	logger.Info("opal_api_shutting_down", "timeout", cfg.ShutdownTimeout.String())

	shutdownCtx, cancel := context.WithTimeout(context.Background(), cfg.ShutdownTimeout)
	defer cancel()
	if err := srv.Shutdown(shutdownCtx); err != nil {
		logger.Error("opal_api_shutdown_error", "err", err)
		os.Exit(1)
	}
	logger.Info("opal_api_stopped")
}

func newLogger(level string) *slog.Logger {
	var lvl slog.Level
	switch level {
	case "debug":
		lvl = slog.LevelDebug
	case "warn":
		lvl = slog.LevelWarn
	case "error":
		lvl = slog.LevelError
	default:
		lvl = slog.LevelInfo
	}
	return slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: lvl}))
}
