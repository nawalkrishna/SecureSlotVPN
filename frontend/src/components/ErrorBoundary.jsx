import { Component } from 'react'

/**
 * Error Boundary for catching React component errors.
 * 
 * Prevents the entire app from crashing on component errors.
 */
export default class ErrorBoundary extends Component {
    constructor(props) {
        super(props)
        this.state = { hasError: false, error: null, errorInfo: null }
    }

    static getDerivedStateFromError(error) {
        return { hasError: true, error }
    }

    componentDidCatch(error, errorInfo) {
        console.error('ErrorBoundary caught error:', error, errorInfo)
        this.setState({ errorInfo })

        // You could log to an error tracking service here
        // logErrorToService(error, errorInfo)
    }

    handleReset = () => {
        this.setState({ hasError: false, error: null, errorInfo: null })
        window.location.href = '/'
    }

    render() {
        if (this.state.hasError) {
            return (
                <div className="error-boundary">
                    <div className="error-content">
                        <div className="error-icon">
                            <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                <circle cx="12" cy="12" r="10" />
                                <line x1="12" y1="8" x2="12" y2="12" />
                                <line x1="12" y1="16" x2="12.01" y2="16" />
                            </svg>
                        </div>
                        <h1>Something went wrong</h1>
                        <p>We're sorry, but something unexpected happened.</p>

                        {process.env.NODE_ENV === 'development' && this.state.error && (
                            <details className="error-details">
                                <summary>Error Details</summary>
                                <pre>{this.state.error.toString()}</pre>
                                {this.state.errorInfo && (
                                    <pre>{this.state.errorInfo.componentStack}</pre>
                                )}
                            </details>
                        )}

                        <div className="error-actions">
                            <button onClick={this.handleReset} className="btn btn-primary">
                                Go to Home
                            </button>
                            <button onClick={() => window.location.reload()} className="btn btn-secondary">
                                Reload Page
                            </button>
                        </div>
                    </div>

                    <style>{`
            .error-boundary {
              min-height: 100vh;
              display: flex;
              align-items: center;
              justify-content: center;
              padding: 2rem;
              background: var(--color-bg-primary, #0a0a0f);
              color: var(--color-text-primary, #f4f4f5);
            }
            
            .error-content {
              text-align: center;
              max-width: 500px;
            }
            
            .error-icon {
              display: inline-flex;
              align-items: center;
              justify-content: center;
              width: 100px;
              height: 100px;
              background: rgba(239, 68, 68, 0.15);
              border-radius: 50%;
              margin-bottom: 1.5rem;
              color: #ef4444;
            }
            
            .error-content h1 {
              margin-bottom: 0.5rem;
              font-size: 1.5rem;
            }
            
            .error-content p {
              color: var(--color-text-secondary, #a1a1aa);
              margin-bottom: 1.5rem;
            }
            
            .error-details {
              text-align: left;
              background: rgba(0, 0, 0, 0.3);
              border-radius: 0.5rem;
              padding: 1rem;
              margin-bottom: 1.5rem;
            }
            
            .error-details summary {
              cursor: pointer;
              font-weight: 500;
              margin-bottom: 0.5rem;
            }
            
            .error-details pre {
              font-size: 0.75rem;
              overflow-x: auto;
              white-space: pre-wrap;
              word-break: break-word;
            }
            
            .error-actions {
              display: flex;
              gap: 1rem;
              justify-content: center;
            }
          `}</style>
                </div>
            )
        }

        return this.props.children
    }
}
