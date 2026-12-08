import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/lib/utils';

// Pill buttons, 44 px high (design.md): primary fill, secondary white with a border.
const buttonVariants = cva(
  'inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-pill text-secondary font-semibold no-underline transition-colors outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-5 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        default: 'bg-primary font-bold text-primary-foreground hover:bg-primary-hover hover:text-primary-foreground',
        destructive: 'bg-danger font-bold text-primary-foreground hover:opacity-90 hover:text-primary-foreground',
        outline: 'border bg-surface text-foreground hover:bg-surface-muted hover:text-foreground',
        secondary: 'border bg-surface text-foreground hover:bg-surface-muted hover:text-foreground',
        ghost: 'text-foreground hover:bg-surface-muted hover:text-foreground',
        danger: 'text-danger hover:bg-surface-muted hover:text-danger',
        link: 'text-primary underline-offset-4 hover:underline',
      },
      size: {
        default: 'min-h-11 px-5',
        sm: 'min-h-9 px-3',
        lg: 'min-h-12 px-6 text-body',
        icon: 'size-11',
      },
    },
    defaultVariants: { variant: 'default', size: 'default' },
  },
);

function Button({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: React.ComponentProps<'button'> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : 'button';
  return <Comp data-slot="button" className={cn(buttonVariants({ variant, size, className }))} {...props} />;
}

export { Button, buttonVariants };
